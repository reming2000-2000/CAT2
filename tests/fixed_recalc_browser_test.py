"""The same fixed-rate release workflow from all three estimate entry points."""
import os

from playwright.sync_api import expect, sync_playwright


BASE = os.environ.get('CAT_TEST_BASE', 'http://127.0.0.1:8000')
COMPANY = '\n'.join('\t'.join(row) for row in [
    ['番号', '区分', '品名', '数量', '単位', '売価金額'],
    ['1', 'FREE部品', '架空の部品', '1', '式', '800000'],
    ['2', '経費', '交換作業費', '1.5', '人工', '87000'],
    ['3', '経費', '消耗資材費', '1', '式', '50000'],
    ['4', '経費', '部品輸送費', '1', '式', '6000'],
    ['5', '経費', '養生・安全対策費', '1', '式', '0'],
    ['6', '経費', '諸経費', '1', '式', '95000'],
])


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    context = browser.new_context(viewport={'width': 1000, 'height': 850}, permissions=['clipboard-read', 'clipboard-write'])
    errors, requests = [], []
    context.on('request', lambda request: requests.append(request.url))

    def new_page():
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE)
        expect(page.locator('#grand-total')).to_have_text('0円')
        expect(page.locator('#company-recalc')).to_be_hidden()
        return page

    def fill(page, id, value):
        field = page.locator('#' + id)
        field.focus()
        field.fill(value)
        field.blur()

    def text(page, id):
        return page.locator('#' + id).inner_text()

    def copy(page):
        page.locator('#copy-simple').click()
        expect(page.locator('#notice')).to_contain_text('簡易版をコピーしました')
        return page.evaluate('navigator.clipboard.readText()')

    def restore(page, memo, proportional=False):
        page.locator('#import-panel').evaluate('panel=>panel.open=true')
        fill(page, 'import-text', memo)
        page.locator('#import-proportional').set_checked(proportional)
        page.locator('#check-import').click()
        page.locator('#apply-import').click()

    def choose(page, *ids):
        panel = page.locator('#company-recalc')
        if not panel.evaluate('panel=>panel.open'):
            expect(panel.locator('summary')).to_have_text('固定額を標準計算に戻す')
            panel.locator('summary').click()
        for id in ids:
            page.locator(f'[data-recalc-item="{id}"]').check()

    def preview(page, id):
        return page.locator(f'[data-recalc-result="{id}"] td').all_text_contents()

    def apply(page):
        before, after, _ = preview(page, 'total')
        assert text(page, 'grand-total') == before
        page.locator('#company-recalc-confirm').click()
        expect(page.locator('#grand-total')).to_have_text(after)
        expect(page.locator('#undo-round')).to_have_text('再計算前に戻す')

    def mode(page, id):
        return page.locator('#row-' + id).get_attribute('data-adoption-mode')

    manual, restored, company = new_page(), new_page(), new_page()
    for id, value in {'parts': '800000', 'workers': '1.5', 'adopt-labor': '87000',
                      'adopt-materials': '50000', 'adopt-shipping': '6000', 'adopt-removal': '0',
                      'adopt-protection': '0', 'adopt-overhead': '95000'}.items():
        fill(manual, id, value)
    memo = copy(manual)
    restore(restored, memo)
    company.locator('#company-panel summary').first.click()
    fill(company, 'company-text', COMPANY)
    company.locator('#company-apply').click()
    for page in (manual, restored, company):
        assert copy(page) == memo
        choose(page, 'materials')
        assert preview(page, 'materials') == ['50,000円', '40,000円', '－10,000円']
        assert preview(page, 'total') == ['1,052,194円', '1,042,194円', '－10,000円']
        page.locator('#company-recalc-cancel').click()
        assert copy(page) == memo
        choose(page, 'materials')
        apply(page)
        assert mode(page, 'materials') == 'auto'
        assert mode(page, 'removal') == mode(page, 'protection') == mode(page, 'overhead') == 'manual'
        assert text(page, 'welfare') == '14,194円'
        page.locator('#undo-round').click()
        assert copy(page) == memo
    expect(company.locator('#adoption-state-protection')).to_have_text('取込の0円を固定中')
    expect(company.locator('#adoption-state-removal')).to_have_text('明細なし・0円固定')
    expect(restored.locator('#adoption-state-protection')).to_have_text('手動固定')
    expect(restored.locator('#adoption-state-removal')).to_have_text('手動固定')
    choose(manual, 'materials')
    fill(manual, 'parts', '-1')
    expect(manual.locator('#company-recalc-confirm')).to_be_disabled()
    expect(manual.locator('#company-recalc-preview')).to_be_hidden()
    fill(manual, 'parts', '900000')
    assert preview(manual, 'total') == ['1,152,194円', '1,147,194円', '－5,000円']
    apply(manual)
    restore(restored, copy(manual))
    assert mode(restored, 'materials') == 'auto' and mode(restored, 'removal') == 'manual'
    for page in (manual, restored):
        fill(page, 'parts', '3500000')
        expect(page.locator('#booked-materials')).to_have_text('70,000円')
        page.locator('#round-standard').click()
    assert copy(manual) == copy(restored)

    zero = new_page()
    fill(zero, 'adopt-removal', '0')
    choose(zero, 'removal')
    assert preview(zero, 'removal') == ['0円', '0円', '0円']
    apply(zero)
    expect(zero.locator('#company-recalc')).to_be_hidden()
    zero.locator('#undo-round').click()
    assert mode(zero, 'removal') == 'manual'
    choose(zero, 'removal')
    fill(zero, 'adopt-removal', '')
    expect(zero.locator('#company-recalc')).to_be_hidden()
    fill(zero, 'parts', '800000')
    zero.locator('details.settings').evaluate('panel=>panel.open=true')
    fill(zero, 'materialsRate', '9')
    fill(zero, 'adopt-materials', '72000')
    assert not zero.locator('#company-recalc').evaluate('el=>el.open')
    choose(zero, 'materials')
    assert preview(zero, 'materials') == ['72,000円', '72,000円', '0円']
    apply(zero)
    fill(zero, 'parts', '3500000')
    expect(zero.locator('#booked-materials')).to_have_text('315,000円')
    expect(zero.locator('#booked-removal')).to_have_text('35,000円')

    mixed = new_page()
    fill(mixed, 'parts', '800000')
    fill(mixed, 'workers', '1.5')
    fill(mixed, 'adopt-protection', '25000')
    restore(mixed, copy(mixed), proportional=True)
    expect(mixed.locator('#company-recalc')).to_be_hidden()
    for id, value in [('adopt-materials', '50000'), ('adopt-shipping', '11000')]:
        fill(mixed, id, value)
    for i, name, amount in [(1, '試運転調整費', '15025'), (2, '現場管理費', '20000'), (3, '外注機械工事費', '58000')]:
        mixed.locator('#add-custom-item').click()
        fill(mixed, f'custom-name-custom_{i}', name)
        fill(mixed, f'custom-amount-custom_{i}', amount)
    fill(mixed, 'adopt-custom_2', '20000')
    fill(mixed, 'adopt-custom_3', '58000')
    mixed.locator('#edit-items').click()
    mixed.locator('#tag-custom_3').select_option('labor')
    mixed.locator('[data-move-item="custom_3"][data-direction="-1"]').click()
    mixed.locator('#edit-items').click()
    mixed.locator('#detail-custom_3').evaluate('panel=>panel.open=true')
    fill(mixed, 'memo-custom_3', '架空の外注')
    mixed.locator('#round-standard').click()
    fill(mixed, 'adopt-overhead', '95000')
    before = copy(mixed)
    extras = [line for line in before.splitlines() if line.startswith('追加')]
    choose(mixed, 'materials', 'overhead')
    assert mixed.locator('[data-recalc-item]:enabled').evaluate_all('els=>els.map(el=>el.dataset.recalcItem)') == ['materials', 'overhead']
    assert preview(mixed, 'total') == ['1,208,656円', '1,211,656円', '＋3,000円']
    apply(mixed)
    expect(mixed.locator('#company-recalc')).to_be_hidden()
    assert mode(mixed, 'overhead') == 'auto' and mode(mixed, 'removal') == 'rounded'
    assert mode(mixed, 'protection') == 'linked' and mode(mixed, 'shipping') == 'manual'
    assert text(mixed, 'welfare') == '23,656円'
    after = copy(mixed)
    assert [line for line in after.splitlines() if line.startswith('追加')] == extras
    assert '架空の外注' in after and '運搬=11,000' in after
    mixed.locator('#undo-round').click()
    assert copy(mixed) == before

    assert not errors, errors
    assert all(url.startswith(BASE + '/') or url.startswith('blob:') for url in requests)
    browser.close()

print('PASS: 3経路とも資材50,000円→40,000円、総額1,052,194円→1,042,194円。0円・同額・最新プレビュー・併用・取消・再復元')
