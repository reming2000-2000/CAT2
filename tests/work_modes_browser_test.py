"""Exercise the shared estimate and the responsive work-mode selector."""
import os

from playwright.sync_api import expect, sync_playwright


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(has_touch=True, reduced_motion='reduce')
    page.goto(os.environ.get('CAT_TEST_BASE', 'http://127.0.0.1:8000'))
    group = page.get_by_role('radiogroup', name='作業モード')
    weekday, holiday, mixed = [group.get_by_role('radio', name=name, exact=True)
                               for name in ('平日', '休日', '平日休日混合')]
    expect(holiday).to_be_checked()
    expect(page.locator('#grand-total')).to_have_text('0円')
    expect(page.locator('#laborPrice')).to_have_value('58000')
    expect(page.locator('#weekdayLaborPrice')).to_have_value('50000')
    dialogs = []

    def accept(dialog):
        dialogs.append(dialog.message)
        dialog.accept()

    page.on('dialog', accept)

    # Restore a proportional link alongside a fixed amount and an extra line.
    for field, value in [('parts', '850000'), ('workers', '6'), ('shipping', '20000')]:
        page.locator('#' + field).fill(value)
    expect(page.locator('#grand-total')).to_have_text('1,516,476円')
    page.locator('#adopt-materials').fill('70000')
    page.locator('#memo-materials').fill('特殊部品')
    page.locator('#adopt-labor').fill('350000')
    page.locator('#add-custom-item').click()
    page.locator('#custom-name-custom_1').fill('試運転調整費')
    page.locator('#custom-amount-custom_1').fill('12045')
    page.locator('.settings > summary').click()
    page.locator('#protectionRate').fill('2.5')
    page.locator('#simple-preview summary').click()
    expect(page.locator('#simple-text')).to_contain_text('特殊部品')
    page.locator('#import-panel > summary').click()
    page.locator('#import-text').fill(page.locator('#simple-text').inner_text())
    page.locator('#import-proportional').check()
    page.locator('#check-import').click()
    page.locator('#apply-import').click()
    original = page.locator('#grand-total').inner_text()
    page.locator('#round-standard').click()

    def snapshot():
        return page.locator('#estimate').evaluate("""root => ({
            inputs: [...root.querySelectorAll('input,select,textarea')].map(e => [e.id, e.value, e.checked]),
            rows: [...root.querySelectorAll('.cost-row')].map(e => [e.id, e.dataset.adoptionMode]),
            total: root.querySelector('#grand-total').textContent,
            copy: root.querySelector('#simple-text').textContent
        })""")

    before = snapshot()
    assert ['row-materials', 'linked'] in before['rows']
    assert ['row-labor', 'manual'] in before['rows']
    assert ['row-custom_1', 'rounded'] in before['rows']
    # Undo is still possible until the next edit. A mode change is now a basic input edit.
    page.locator('#undo-round').click()
    expect(page.locator('#grand-total')).to_have_text(original)
    page.locator('#round-standard').click()
    assert snapshot() == before
    for width in [1440, 1050, 901, 768, 760, 414, 375, 360, 320]:
        page.set_viewport_size({'width': width, 'height': 850})
        for radio, text in [(weekday, '平日 50,000'), (mixed, '合計 6人'), (holiday, '休日 58,000')]:
            radio.tap()
            expect(radio).to_be_checked()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert radio.bounding_box()['height'] >= 44
            expect(page.locator('#work-modes')).to_contain_text(text, use_inner_text=True)
            for selector in ['#reset', '#company-panel', '#estimate-form', '#grand-total', '#save-image']:
                expect(page.locator(selector)).to_be_visible()
            assert page.locator('#basic-fields input').count() == (4 if radio == mixed else 3)
            expect(page.locator('#standard-labor')).to_have_text('348,000円' if radio == holiday else '300,000円')
            expect(page.locator('#booked-labor')).to_have_text('350,000円')
            expect(page.locator('#standard-shipping')).to_have_text('44,000円')
            expect(page.locator('#labor-cost')).to_have_text('216,000円')
            assert snapshot()['rows'] == before['rows']
            expect(page.locator('#undo-round')).to_be_hidden()
        assert len(dialogs) == 1 and '6人' in dialogs.pop()
        expect(page.locator('#grand-total')).to_be_visible()
        assert snapshot() == before

    holiday.press('ArrowLeft')
    expect(weekday).to_be_checked()
    weekday.press('ArrowRight')
    expect(holiday).to_be_checked()
    assert not dialogs
    assert snapshot() == before
    page.locator('#parts').focus()  # Focus removes group separators before replacing the value.
    page.locator('#parts').fill('1700000')
    expect(page.locator('#booked-materials')).to_have_text('140,000円')
    expect(page.locator('#booked-labor')).to_have_text('350,000円')
    mixed.click()
    page.locator('#reset').click()
    expect(holiday).to_be_checked()
    expect(page.locator('#grand-total')).to_have_text('0円')
    expect(page.locator('#workers')).to_have_value('0')
    mixed.click()
    expect(page.locator('#weekdayWorkers')).to_have_value('0')
    page.locator('#weekdayWorkers').fill('1.125')
    page.locator('#workers').fill('2.5')
    # Radio input bubbles to the form before the mode change is confirmed.
    unrounded = page.locator('#grand-total').inner_text()
    page.locator('#round-standard').click()
    expect(page.locator('#undo-round')).to_be_visible()
    page.remove_listener('dialog', accept)
    page.once('dialog', lambda d: d.dismiss())
    before = snapshot()
    weekday.click()
    expect(mixed).to_be_checked()
    assert snapshot() == before
    expect(page.locator('#work-mode-status')).to_have_text('平日休日混合')
    page.locator('#undo-round').click()
    expect(page.locator('#grand-total')).to_have_text(unrounded)
    page.on('dialog', accept)
    weekday.click()
    expect(page.locator('#weekdayWorkers')).to_have_value('3.625')
    mixed.click()
    expect(page.locator('#workers')).to_have_value('0')
    dialogs.clear()
    weekday.click()
    holiday.click()
    expect(page.locator('#workers')).to_have_value('3.625')
    assert not dialogs
    page.locator('#workers').fill('1.2345')
    weekday.click()
    expect(holiday).to_be_checked()
    expect(page.locator('#workers')).to_be_focused()
    expect(page.locator('#copy-simple')).to_be_disabled()
    page.locator('#workers').fill('1')
    mixed.click()
    page.locator('#weekdayWorkers').fill('1000000')
    expect(page.locator('#workers-error')).to_contain_text('合計作業人員')
    expect(page.locator('#copy-simple')).to_be_disabled()
    page.locator('#weekdayWorkers').fill('2')
    expect(page.locator('#copy-simple')).to_be_enabled()
    page.reload()
    expect(holiday).to_be_checked()
    expect(page.locator('#estimate-form')).to_be_visible()
    expect(page.locator('#workers')).to_have_value('0')
    expect(page.locator('#grand-total')).to_have_text('0円')
    browser.close()
    print('PASS: 休日初期表示・モード切替・入力/固定/連動/端数と取消・キーボード・再読み込み')
