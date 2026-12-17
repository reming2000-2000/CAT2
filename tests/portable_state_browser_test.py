"""Repeat real edits on an original and a restored estimate."""
from playwright.sync_api import expect, sync_playwright


BASE = 'http://127.0.0.1:8000'


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    context = browser.new_context(permissions=['clipboard-read', 'clipboard-write'])
    errors, requests = [], []
    context.on('request', lambda request: requests.append(request.url))

    def new_page():
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE)
        expect(page.locator('#grand-total')).to_have_text('0円')
        return page

    def fill(page, id, value):
        field = page.locator('#' + id)
        field.focus()
        field.fill(value)
        field.blur()

    def settings(page):
        page.locator('details.settings').evaluate('panel=>panel.open=true')

    def copy(page):
        page.locator('#copy-simple').click()
        expect(page.locator('#notice')).to_contain_text('簡易版をコピーしました')
        return page.evaluate('navigator.clipboard.readText()')

    def prepare(page, text, default):
        page.locator('#import-panel').evaluate('panel=>panel.open=true')
        page.locator('#import-text').fill(text)
        assert page.locator('#import-proportional').is_checked() == default

    def restore(page, text, default=False, convert=None):
        prepare(page, text, default)
        if convert is not None:
            page.locator('#import-proportional').set_checked(convert)
        page.locator('#check-import').click()
        expect(page.locator('#import-preview')).to_be_visible()
        preview = page.locator('#import-summary').inner_text()
        page.locator('#apply-import').click()
        expect(page.locator('#import-notice')).to_contain_text('計算条件を反映しました')
        assert page.locator('#grand-total').inner_text() in preview
        return preview

    def snapshot(page):
        return page.evaluate("""() => ({
            conditions: Object.fromEntries(Object.entries(state.p).map(([id,value])=>[id,String(value)])),
            modes: partsRateModes, overheadMode: overheadMode(), overheadRounded,
            rows: state.rows.map(r=>[
                r.label, r.tag, String(r.standard), String(r.adopted), String(r.booked), state.memos[r.id],
                document.getElementById('row-'+r.id).dataset.adoptionMode
            ]),
            links: Object.fromEntries(Object.entries(rateLinks).map(([id,r])=>[id,[String(r.amount),String(r.base)]])),
            totals: [state.subtotal,state.overhead,state.welfare,state.total,state.standardTotal].map(String)
        })""")

    def mode(page, id):
        return page.locator('#row-' + id).get_attribute('data-adoption-mode')

    source, restored = new_page(), new_page()
    fill(source, 'parts', '800000')
    auto_memo = copy(source)
    assert auto_memo.splitlines()[-1] == '状態：自自'
    restore(restored, auto_memo)
    assert snapshot(source) == snapshot(restored)
    for page in [source, restored]:
        fill(page, 'parts', '3500000')
        expect(page.locator('#materialsRate')).to_have_value('2')
        expect(page.locator('#removalRate')).to_have_value('1')
    assert snapshot(source) == snapshot(restored)

    source.locator('#round-standard').click()
    restore(restored, copy(source))
    assert snapshot(source) == snapshot(restored)
    for page in [source, restored]:
        fill(page, 'parts', '500123')
        fill(page, 'workers', '1.5')
        expect(page.locator('#booked-materials')).to_have_text('70,000円')
        expect(page.locator('#booked-labor')).to_have_text('0円')
        page.locator('#round-standard').click()
        expect(page.locator('#booked-materials')).to_have_text('25,000円')
        expect(page.locator('#booked-labor')).to_have_text('87,000円')
    assert snapshot(source) == snapshot(restored)

    source = new_page()
    fill(source, 'parts', '800000')
    settings(source)
    fill(source, 'materialsRate', '9')
    mixed_rates = copy(source)
    assert mixed_rates.endswith('状態：手自')
    restore(restored, mixed_rates)
    for page in [source, restored]:
        fill(page, 'parts', '3500000')
        expect(page.locator('#materialsRate')).to_have_value('9')
        expect(page.locator('#removalRate')).to_have_value('1')
    assert snapshot(source) == snapshot(restored)

    # Old compact copies default to conversion and hold both saved setting values.
    old = '\n'.join(mixed_rates.splitlines()[:-1])
    restore(restored, old, default=True, convert=False)
    fill(restored, 'parts', '3500000')
    assert snapshot(restored)['modes'] == {'materialsRate': 'imported', 'removalRate': 'imported'}
    expect(restored.locator('#removalRate')).to_have_value('3')
    recovered_old = copy(restored)
    assert recovered_old.endswith('状態：復復')
    restore(restored, recovered_old)
    assert copy(restored) == recovered_old

    fill(source, 'parts', '800000')
    fill(source, 'workers', '1.5')
    fill(source, 'shipping', '12345')
    fill(source, 'adopt-protection', '15000')
    restore(source, copy(source), convert=True)
    fill(source, 'adopt-removal', '0')
    fill(source, 'adopt-shipping', '18345')
    source.locator('#edit-items').click()
    extras = [('試運転調整費','23123','parts'), ('現場管理費','12000',None),
              ('外注機械工事費','58021','protection'), ('出張費','17025',None),
              ('宿泊費','8200',''), ('現場管理費','12000',None), ('削除確認','8201',None)]
    for i, (name, value, before) in enumerate(extras, 1):
        button = '#add-custom-item' if before is None else f'[data-insert-before="{before}"]'
        source.locator(button).click()
        fill(source, f'custom-name-custom_{i}', name)
        fill(source, f'custom-amount-custom_{i}', value)
    source.locator('#tag-custom_3').select_option('labor')
    source.locator('#tag-custom_4').select_option('shipping')
    source.locator('#detail-custom_2').evaluate('panel=>panel.open=true')
    fill(source, 'memo-custom_2', '固定側／"確認"')
    fill(source, 'adopt-custom_2', '12000')
    fill(source, 'adopt-custom_5', '0')
    source.locator('#round-standard').click()
    assert mode(source, 'custom_2') == 'manual' and mode(source, 'custom_6') == 'rounded'
    before_move = snapshot(source)['totals']
    source.locator('[data-move-item="custom_6"][data-direction="-1"]').click()
    assert snapshot(source)['totals'] == before_move
    source.locator('[data-remove-custom="custom_7"]').click()
    source.locator('#edit-items').click()
    memo = copy(source)
    assert '\n内訳：' in memo and '\n連動：養生' in memo
    preview = restore(restored, memo)
    assert '（端数調整済み）' in preview and '（手動の掛率を保持）' in preview
    assert snapshot(source) == snapshot(restored)

    # Explicit opt-in converts only the eligible amounts and removes those rounding markers.
    converted = new_page()
    restore(converted, memo, convert=True)
    assert mode(converted, 'materials') == 'linked' and mode(converted, 'removal') == 'linked'
    assert mode(converted, 'protection') == 'linked' and mode(converted, 'overhead') == 'rounded'
    assert snapshot(converted)['totals'] == snapshot(source)['totals']
    assert '資材' not in copy(converted).splitlines()[-1]
    for _ in range(2):
        assert copy(restored) == memo
        restore(restored, memo)
        assert snapshot(source) == snapshot(restored)

    before = snapshot(restored)
    prepare(restored, memo.replace('状態：手自', '状態：不自'), default=False)
    restored.locator('#check-import').click()
    expect(restored.locator('#import-error')).to_contain_text('計算状態')
    expect(restored.locator('#import-preview')).to_be_hidden()
    assert snapshot(restored) == before

    def round_both():
        for page in [source, restored]:
            page.locator('#round-standard').click()
        assert snapshot(source) == snapshot(restored)

    for field, value in [('parts','900000'),('parts','3500000'),('workers','2.25'),('overheadRate','12.5')]:
        for page in [source, restored]:
            settings(page)
            fill(page, field, value)
        assert snapshot(source) == snapshot(restored), field
    round_both()
    for page in [source, restored]:
        expect(page.locator('#booked-materials')).to_have_text('315,000円')
        expect(page.locator('#booked-removal')).to_have_text('0円')
        expect(page.locator('#booked-protection')).to_have_text('65,625円')
        expect(page.locator('#booked-shipping')).to_have_text('18,345円')
        expect(page.locator('#welfare')).to_have_text('30,753円')
        fill(page, 'adopt-labor', '131000')
        fill(page, 'adopt-shipping', '')
        expect(page.locator('#booked-shipping')).to_have_text('21,345円')
    round_both()
    assert copy(source) == copy(restored)
    print('PASS: 価格帯・手動/復元率・同名追加・固定0円/同額・端数と再調整・連動・旧形式・再出力',
          source.locator('#grand-total').inner_text(), f'混在メモの状態行 +{len(memo.splitlines()[-1]) + 1}文字')
    assert not errors, errors
    assert all(url.startswith(BASE + '/') or url.startswith('blob:') for url in requests)
    browser.close()
