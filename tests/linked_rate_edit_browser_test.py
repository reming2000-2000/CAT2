"""Committed rate edits and round trips for the four inherited rates."""
from decimal import Decimal, ROUND_DOWN

from playwright.sync_api import expect, sync_playwright


BASE = 'http://127.0.0.1:8000'
RATES = {'materials': ('5', '6'), 'removal': ('3', '4'),
         'protection': ('2', '0'), 'overhead': ('10', '11')}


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

    def restore(page, memo, proportional):
        page.locator('#import-panel').evaluate('el=>el.open=true')
        page.locator('#import-text').fill(memo)
        page.locator('#import-proportional').set_checked(proportional)
        page.locator('#check-import').click()
        page.locator('#apply-import').click()
        page.locator('details.settings').evaluate('el=>el.open=true')

    def copy(page):
        page.locator('#copy-simple').click()
        expect(page.locator('#notice')).to_contain_text('簡易版をコピーしました')
        return page.evaluate('navigator.clipboard.readText()')

    def text(page, id):
        return page.locator('#' + id).inner_text()

    def mode(page, item):
        return page.locator('#row-' + item).get_attribute('data-adoption-mode')

    def decimal_amount(page, id):
        return Decimal(text(page, id).replace(',', '').removesuffix('円'))

    seed = new_page()
    for id, value in {'parts': '850000', 'workers': '1.5', 'shipping': '12345',
                      'adopt-materials': '70000', 'adopt-removal': '30000', 'adopt-protection': '25000',
                      'adopt-overhead': '120000', 'adopt-labor': '87100'}.items():
        seed.locator('#' + id).fill(value)
    for i, label, amount in [(1, '試運転調整費', '12345'), (2, '宿泊費', '10001')]:
        seed.locator('#add-custom-item').click()
        seed.locator(f'#custom-name-custom_{i}').fill(label)
        seed.locator(f'#custom-amount-custom_{i}').fill(amount)
    seed.locator('#adopt-custom_2').fill('0')
    seed.locator('#edit-items').click()
    seed.locator('#tag-custom_1').select_option('labor')
    restore(seed, copy(seed), True)
    memo = copy(seed)
    assert '\n連動：' in memo
    subtotal = decimal_amount(seed, 'subtotal')

    for item, (old, new) in RATES.items():
        page = new_page()
        restore(page, memo, False)
        field = page.locator('#' + item + 'Rate')
        initial = [text(page, id) for id in ['booked-' + item, 'grand-total']]
        adopted = page.locator('#adopt-' + item).input_value()

        def assert_held():
            assert mode(page, item) == 'linked'
            assert [text(page, id) for id in ['booked-' + item, 'grand-total']] == initial
            assert page.locator('#adopt-' + item).input_value() == adopted

        for equivalent in [old + '.0', old + '.000', '0' + old + '.000']:
            field.fill(equivalent)
            field.press('Tab')
            assert_held()
            assert field.input_value() == old
        field.fill('')
        assert_held()
        field.blur()
        assert field.input_value() == old
        expect(page.locator('#setting-changes')).to_be_hidden()
        field.fill(old + '.')
        expect(field).to_have_attribute('aria-invalid', 'true')
        expect(page.locator('#' + item + 'Rate-error')).not_to_be_empty()
        expect(page.locator('#copy-simple')).to_be_disabled()
        field.press('Enter')
        expect(field).to_be_focused()
        field.press('Tab')
        assert_held()
        expect(field).to_have_attribute('aria-invalid', 'true')
        field.fill(new)  # A valid intermediate value also leaves the original estimate intact.
        assert_held()
        expect(page.locator('#setting-changes')).to_be_hidden()
        field.fill(old)
        field.press('Enter')
        assert_held()
        assert copy(page) == memo

        page.locator('#parts').focus()
        page.locator('#parts').fill('1700000')
        moved_subtotal = decimal_amount(page, 'subtotal')
        if item == 'overhead':
            expected = (Decimal(120000) * moved_subtotal / subtotal).quantize(Decimal('0.000000000001'), rounding=ROUND_DOWN)
        else:
            expected = Decimal(initial[0].replace(',', '').removesuffix('円')) * 2
        actual = decimal_amount(page, 'booked-' + item)
        assert actual == expected, (item, actual, expected, subtotal, moved_subtotal)

        field.fill(new)
        assert mode(page, item) == 'linked'
        field.press('Enter' if item != 'overhead' else 'Tab')
        assert mode(page, item) == 'auto'
        for other in RATES.keys() - {item}:
            assert mode(page, other) == 'linked'
        assert mode(page, 'labor') == mode(page, 'custom_2') == 'manual'
        assert text(page, 'booked-custom_2') == '0円'
        base = decimal_amount(page, 'subtotal') if item == 'overhead' else Decimal(1700000)
        assert decimal_amount(page, 'booked-' + item) == base * Decimal(new) / 100
        welfare = int((Decimal(87100) + 12345) * Decimal('0.16315'))
        assert decimal_amount(page, 'welfare') == welfare
        assert decimal_amount(page, 'grand-total') == decimal_amount(page, 'subtotal') + decimal_amount(page, 'booked-overhead') + welfare
        before = text(page, 'grand-total')
        page.locator('#round-standard').click()
        assert mode(page, item) == 'rounded'
        assert all(mode(page, other) == 'linked' for other in RATES.keys() - {item})
        assert text(page, 'booked-custom_1') == '12,300円'
        assert text(page, 'booked-custom_2') == '0円'
        page.locator('#undo-round').click()
        assert text(page, 'grand-total') == before
        page.close()

    expect(seed.locator('#mode-materialsRate')).to_have_attribute('data-mode', 'auto')
    seed.locator('#parts').focus()
    seed.locator('#parts').fill('1500000')
    seed.locator('#materialsRate').fill('03.000')
    seed.locator('#materialsRate').press('Tab')
    expect(seed.locator('#mode-materialsRate')).to_have_attribute('data-mode', 'auto')
    seed.locator('#parts').focus()
    seed.locator('#parts').fill('500000')
    expect(seed.locator('#materialsRate')).to_have_value('7')
    assert mode(seed, 'materials') == 'linked'
    assert not errors, errors
    assert all(url.startswith(BASE + '/') or url.startswith('blob:') for url in requests)
    browser.close()

print('PASS: 4費目の同値・空欄・無効値訂正・確定・キーボード操作、簡易復元、価格帯連動、混在時の端数調整と取消')
