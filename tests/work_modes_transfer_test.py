"""CAT２ integration checks in Chromium. Use the same static server as browser_test.py."""
import os
import re
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('CAT_TEST_BASE', 'http://127.0.0.1:8000').rstrip('/')
MODES = {'holiday': '休日', 'weekday': '平日', 'mixed': '平日休日混合'}
# Fixed CAT 1 text, independent of the current encoder.
OLD = """見積1,531,634円（税別）｜部品850,000円・6人・部品送料20,000円
掛率：資材5%／撤去3%／養生2%／諸経費10%／福利16.315%
単価：作業60,000円／人・運搬4,000円／人
採用：すべて標準
諸経費標準（自動）｜端数調整なし｜その他は標準"""
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    context = browser.new_context(permissions=['clipboard-read', 'clipboard-write'], accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(4500)
    errors, requests, dialogs = [], [], []

    def accept(dialog):
        dialogs.append(dialog.message)
        dialog.accept()

    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('request', lambda r: requests.append(r.url))
    page.on('dialog', accept)
    page.goto(BASE)
    page.wait_for_load_state('networkidle')

    def field(key):
        return page.locator('#' + key)

    def fill(key, value):
        field(key).focus()
        field(key).fill(value)
        field(key).blur()

    def check_mode(mode):
        expect(field('work-modes')).to_have_attribute('data-mode', mode)
        expect(field('work-mode-status')).to_have_text(MODES[mode])
        expect(field('work-mode-status')).to_have_attribute('data-mode', mode)

    def select(mode):
        page.get_by_role('radio', name=MODES[mode], exact=True).check()
        check_mode(mode)

    def simple():
        field('copy-simple').click()
        expect(field('notice')).to_contain_text('簡易版をコピーしました')
        return page.evaluate('navigator.clipboard.readText()')

    def snapshot():
        return page.evaluate("""() => ({
            mode: document.querySelector('[name=work-mode]:checked').value,
            fields: [...document.querySelectorAll('#estimate-form input,#estimate-form select')].map(e=>[e.id,e.value]),
            rows: state.rows.map(r=>[r.id,r.tag,String(r.standard),String(r.booked),String(r.adopted),state.memos[r.id]]),
            total: String(state.total), memo:simpleText()
        })""")

    def prepare(text, proportional):
        field('import-panel').evaluate('e=>e.open=true')
        fill('import-text', text)
        assert field('import-proportional').is_checked() == proportional
        field('check-import').click()

    def restore(text, mode, proportional=False):
        dialogs.clear()
        before = snapshot()
        prepare(text, proportional)
        expect(field('import-preview')).to_be_visible()
        preview = field('import-summary').inner_text()
        for phrase in ['作業モード：' + MODES[mode] + '\n', '平日作業人員：', '休日作業人員：',
                       '平日作業売価単価：', '休日作業売価単価：', '合計作業人員：']:
            assert phrase in preview, phrase
        assert before == snapshot()
        field('apply-import').click()
        assert not dialogs
        check_mode(mode)
        assert field('grand-total').inner_text() in preview
        return preview

    def copy_row(key, value):
        field('copy-' + key).click()
        expect(field('copy-' + key)).to_have_class(re.compile('is-copied'))
        assert page.evaluate('navigator.clipboard.readText()') == value

    # The same form and rate settings are retained. Enter follows only active fields.
    fill('parts', '850000')
    fill('shipping', '20000')
    fill('workers', '6')
    expect(field('grand-total')).to_have_text('1,516,476円')
    select('weekday')
    expect(field('setting-changes')).to_be_hidden()
    field('parts').press('Enter')
    expect(field('weekdayWorkers')).to_be_focused()
    field('weekdayWorkers').press('Enter')
    expect(field('shipping')).to_be_focused()
    select('mixed')
    field('weekdayWorkers').press('Enter')
    expect(field('workers')).to_be_focused()
    fill('weekdayWorkers', '3')
    fill('workers', '2')
    for key, value in {'standard-labor': '266,000', 'standard-shipping': '40,000',
                       'labor-cost': '180,000', 'subtotal': '1,241,000', 'booked-overhead': '124,100',
                       'welfare': '43,397', 'grand-total': '1,408,497', 'standard-total': '1,408,497'}.items():
        expect(field(key)).to_have_text(value + '円')
    fill('discount-rate', '10')
    expect(field('discount-rate-after')).to_have_text('1,267,647.3円')
    copy_row('amount-labor', '266,000')
    copy_row('basis-shipping', '5人×4,000+20,000')
    copy_row('cost-labor', '180,000')
    copy_row('amount-welfare', '43,397')
    copy_row('cost-welfare', '28,642')
    labor = '平日3人×50,000+休日2人×58,000'
    copy_row('basis-labor', labor)
    plain_mixed = simple()

    # Text and the actual canvas share the same lines, including long wrapped notes.
    fill('adopt-labor', '270000')
    fill('memo-labor', '確認／' * 32)
    copy_row('basis-labor', labor + '+4,000')
    copy_row('amount-labor', '270,000')
    page.evaluate("""() => {
        const original=CanvasRenderingContext2D.prototype.fillText;
        window.pngLines=[];
        CanvasRenderingContext2D.prototype.fillText=function(t,x,y,...args) {
            if(this.canvas.width===2240)pngLines.push(t);
            return original.call(this,t,x,y,...args);
        };
    }""")
    field('copy-text').click()
    expect(field('notice')).to_have_text('結果をコピーしました')
    text = page.evaluate('navigator.clipboard.readText()')
    with page.expect_download() as download:
        field('save-image').click()
    assert re.fullmatch(r'estimate_\d{8}_\d{6}\.png', download.value.suggested_filename)
    assert Path(download.value.path()).read_bytes()[:8] == b'\x89PNG\r\n\x1a\n'
    canvas = page.evaluate("pngLines.join('')")
    for line in ['作業モード：平日休日混合', '合計作業人員：5人', '平日：3人 × 50,000円 ＝ 150,000円',
                 '休日：2人 × 58,000円 ＝ 116,000円', '見積計上額：270,000円',
                 '原価（参考）：5人 × 36,000円 ＝ 180,000円', '標準見積総額：1,408,497円',
                 '諸経費：124,500円', '法定福利費（採用交換作業費 × 16.315％・切り捨て）：44,050円',
                 '確認／' * 32, '現在の採用見積総額：1,413,550円']:
        assert line in text and line in canvas, line

    select('holiday')
    expect(field('booked-labor')).to_have_text('270,000円')
    expect(field('diff-labor')).to_have_text('－20,000円')
    expect(field('standard-labor')).to_have_text('290,000円')
    expect(field('discount-rate-after')).to_have_text('1,272,195円')
    for key in ['amount-labor', 'cost-labor', 'basis-shipping']:
        expect(field('copy-' + key)).to_have_class(re.compile('is-copied'))
    expect(field('copy-basis-labor')).not_to_have_class(re.compile('is-copied'))
    copy_row('basis-labor', '5人×58,000-20,000')
    select('weekday')
    copy_row('basis-labor', '平日5人×50,000+20,000')
    fill('adopt-labor', '170000')
    expect(field('labor-cost-warning')).to_be_visible()
    fill('adopt-labor', '')
    fill('weekdayWorkers', '1.125')
    field('round-standard').click()
    expect(field('booked-labor')).to_have_text('56,200円')
    select('holiday')
    expect(field('booked-labor')).to_have_text('56,200円')
    expect(field('standard-labor')).to_have_text('65,250円')
    field('round-standard').click()
    expect(field('booked-labor')).to_have_text('65,200円')
    field('undo-round').click()
    expect(field('booked-labor')).to_have_text('56,200円')

    field('reset').click()
    page.locator('.settings').evaluate('el=>el.open=true')
    fill('weekdayLaborPrice', '52000.25')
    fill('laborPrice', '61000')
    fill('parts', '850000')
    fill('workers', '2')
    fill('adopt-shipping', '0')
    fill('adopt-overhead', '120000')
    expect(field('setting-change-list').locator('li')).to_have_count(2)
    memos = {}
    for mode in MODES:
        select(mode)
        if mode == 'mixed':
            fill('workers', '0')
            fill('weekdayWorkers', '0')
        memos[mode] = simple()
        assert '平日52,000.25円／人・休日61,000円／人' in memos[mode]
    assert '平日0人・休日0人' in memos['mixed']
    legacy = page.evaluate("""() => {
      const p=Object.fromEntries(Object.entries({...E.defaults,workers:'6',laborPrice:'60000',
        parts:'850000',shipping:'20000'}).map(([k,v])=>[k,E.decimal(v)]));
      return EstimatePortable.encodeV1({p,extraItems:[],memos:{},...E.calculate(p,{},'auto')},'旧版','auto',false);
    }""")
    for start in MODES:
        for mode, memo in memos.items():
            select(start)
            restore(memo, mode)
            assert simple() == memo
            expect(field('row-shipping')).to_have_attribute('data-adoption-mode', 'manual')
            expect(field('row-overhead')).to_have_attribute('data-overhead-mode', 'manual')
        for old, proportional in [(OLD + '\n状態：自自', False), (OLD, True), (legacy, True)]:
            select(start)
            preview = restore(old, 'holiday', proportional)
            assert '休日作業売価単価：60,000円／人' in preview
            expect(field('grand-total')).to_have_text('1,531,634円')
            expect(field('laborPrice')).to_have_value('60,000')
            expect(field('weekdayLaborPrice')).to_have_value('50,000')
    restore(plain_mixed, 'mixed')
    before = snapshot()
    prepare(memos['weekday'], False)
    field('import-panel').evaluate('e=>e.open=false')
    assert before == snapshot()
    for old, bad in [('平日3人', '平日-1人'), ('休日2人', '不明2人'), ('50,000', '50,00'),
                     ('58,000', '58,001'), ('1,408,497', '1,408,498')]:
        prepare(plain_mixed.replace(old, bad), False)
        expect(field('import-error')).not_to_be_empty()
        expect(field('import-preview')).to_be_hidden()
        assert snapshot() == before
    print('PASS: 3×3モード＋各旧形式の確認・反映と失敗時保護、コピー・PNG・端数再調整')

    # Company sales stay fixed. The unlabelled day assignment always remains reviewable.
    field('reset').click()
    header = '品名\t数量\t単位\t売価金額\t算定根拠\n'
    single = header + '交換作業費\t5\t人工\t290000\t'
    split = header + '交換作業費\t5\t人工\t270000\t' + labor + '+4,000'

    def paste(source):
        field('company-panel').evaluate('e=>e.open=true')
        fill('company-text', source)
        expect(field('company-review')).to_be_visible()

    select('weekday')
    paste(single)
    expect(field('company-work-mode')).to_contain_text('平日（選択中）')
    field('company-apply').click()
    check_mode('weekday')
    expect(field('standard-labor')).to_have_text('250,000円')
    expect(field('booked-labor')).to_have_text('290,000円')
    select('mixed')
    page.set_viewport_size({'width': 320, 'height': 750})
    paste(single)
    expect(field('company-apply')).to_be_disabled()
    expect(field('company-weekday-workers')).to_be_visible()
    expect(field('company-workers')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    fill('company-weekday-workers', '3')
    expect(field('company-apply')).to_be_disabled()
    fill('company-workers', '2')
    field('company-apply').click()
    expect(field('standard-labor')).to_have_text('266,000円')
    expect(field('adoption-state-labor')).to_have_text('取込額を固定中')
    select('holiday')
    paste(split)
    expect(field('company-workers-help')).to_have_text('平日3人工・休日2人工')
    check_mode('holiday')
    field('company-apply').click()
    check_mode('mixed')
    expect(field('booked-labor')).to_have_text('270,000円')
    expect(field('standard-labor')).to_have_text('266,000円')
    expect(field('labor-cost')).to_have_text('180,000円')
    select('weekday')
    field('round-standard').click()
    expect(field('booked-labor')).to_have_text('270,000円')
    expect(field('adoption-state-labor')).to_have_text('取込額を固定中')

    # In-flight successes are checked against each actual string after switching.
    page.set_viewport_size({'width': 1280, 'height': 920})
    restore(plain_mixed, 'mixed')
    page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {configurable:true, value:{
      writeText: text=>new Promise((ok,fail)=>{window.done=ok;window.reject=fail;})}})""")
    field('copy-basis-labor').click()
    select('weekday')
    page.evaluate('window.done()')
    expect(field('copy-basis-labor')).to_be_enabled()
    expect(field('copy-basis-labor')).not_to_have_class(re.compile('is-copied'))
    expect(field('row-copy-feedback-labor')).to_be_hidden()
    field('copy-cost-labor').click()
    select('holiday')
    page.evaluate('window.done()')
    expect(field('copy-cost-labor')).to_have_class(re.compile('is-copied'))
    field('copy-simple').click()
    select('weekday')
    page.evaluate('window.done()')
    expect(field('notice')).to_contain_text('入力変更前')
    field('copy-basis-labor').click()
    page.evaluate('window.reject()')
    expect(field('row-copy-area-labor')).to_have_value('平日5人×50,000')
    field('copy-simple').click()
    page.evaluate('window.reject()')
    expect(field('copy-area')).to_have_value(page.evaluate('simpleText()'))
    assert not errors, errors
    assert all(url.startswith((BASE + '/', 'blob:')) for url in requests)
    assert page.evaluate('localStorage.length+sessionStorage.length') == 0 and context.cookies() == []
    print('PASS: 社内見積の区分・手動振り分け・取込固定、非同期と手動コピー、外部通信・保存なし')
    browser.close()
