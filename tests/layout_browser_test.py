"""CAT２ desktop layout, narrow viewports and non-destructive disclosure panels."""
import os
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('CAT_TEST_BASE', 'http://127.0.0.1:8000')
DESKTOP = [(1280, 720), (1366, 768), (1440, 900), (1920, 1080)]
# Browser zoom reduces the CSS viewport. Exercise the corresponding breakpoints.
ZOOMED = [(round(w / 1.25), round(h / 1.25)) for w, h in DESKTOP]
MOBILE = [(390, 844), (360, 800), (320, 640)]
MODES = {'holiday': '休日', 'weekday': '平日', 'mixed': '平日休日混合'}

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(reduced_motion='reduce')
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.on('dialog', lambda dialog: dialog.accept())
    page.goto(BASE)
    page.wait_for_load_state('networkidle')
    find = page.locator

    def check_layout(width, height, mode):
        page.set_viewport_size({'width': width, 'height': height})
        page.evaluate('scrollTo(0, 0)')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, mode)
        header = find('.masthead').bounding_box()
        badge = find('#work-mode-status').bounding_box()
        assert 0 <= badge['x'] and badge['x'] + badge['width'] <= find('#pixel-companion').bounding_box()['x']
        assert badge['y'] >= 0 and badge['y'] + badge['height'] <= header['height']
        fields = find('#basic-fields input').all()
        assert len(fields) == (4 if mode == 'mixed' else 3)
        assert find('#work-modes').bounding_box()['y'] < fields[0].bounding_box()['y']
        panels = [find('#' + key + '-panel').bounding_box() for key in ('import', 'company')]
        if width > 760:
            assert all(panel['width'] < find('.basic-panel').bounding_box()['width'] / 2 for panel in panels)
            assert find('#row-labor').evaluate('el => getComputedStyle(el).minHeight') == '84px'
            assert panels[0]['y'] == panels[1]['y']
            assert panels[0]['x'] + panels[0]['width'] < panels[1]['x']
            assert find('#breakdown-title').bounding_box()['y'] < height
            switch = find('.mode-switch').bounding_box()
            guide = find('#work-mode-guide').bounding_box()
            assert switch['x'] + switch['width'] < guide['x']
            assert switch['y'] <= guide['y'] < switch['y'] + switch['height']
            for left, right in zip(fields, fields[1:]):
                a, b = left.bounding_box(), right.bounding_box()
                assert a['y'] == b['y'] and a['x'] + a['width'] < b['x']
        else:
            assert panels[0]['y'] + panels[0]['height'] < panels[1]['y']
        # Hit testing catches overlapping controls even when the page width is correct.
        assert page.evaluate("""() => [...document.querySelectorAll(
          '#reset, #work-modes input, #basic-fields input, .tool-group summary.tool, #round-standard, #edit-items'
        )].every(el => {
          const r = el.getBoundingClientRect();
          const x = r.left + r.width / 2, y = r.top + r.height / 2;
          return r.width > 0 && r.height >= 38 && r.left >= 0 && r.right <= innerWidth &&
                 (y >= innerHeight || el.contains(document.elementFromPoint(x, y)));
        })"""), (width, mode)
        find('#row-labor').evaluate('e => e.scrollIntoView({block:"center"})')
        assert find('.masthead').bounding_box()['y'] == 0
        expect(find('#work-mode-status')).to_have_text(MODES[mode])
        assert find('#row-labor .basis').evaluate('e => e.scrollWidth <= e.clientWidth + 1')
        copy = find('#copy-basis-labor').bounding_box()
        assert min(copy['width'], copy['height']) >= (32 if width > 760 else 44)
        assert copy['x'] + copy['width'] <= width

    expect(find('.export-actions .primary')).to_have_id('copy-simple')
    expect(find('.export-actions button').first).to_have_id('copy-simple')
    expect(find('.basic-panel [role=radiogroup]')).to_have_count(1)
    expect(find('#work-mode-status')).to_have_text('休日')
    for mode in MODES:
        find('#reset').click()
        expect(find('#work-mode-status')).to_have_text('休日')
        find(f'[name=work-mode][value={mode}]').check()
        for populated in (False, True):
            if populated:
                for field in find('#basic-fields input').all():
                    value = {'parts': '850000', 'shipping': '20000'}.get(field.get_attribute('id'), '12.375')
                    field.focus()
                    field.fill(value)
                    field.blur()
                expect(find('#save-image')).to_be_enabled()
            for w, h in DESKTOP + ZOOMED + MOBILE:
                check_layout(w, h, mode)

    # Secondary controls remain keyboard accessible and retain edits across folds.
    for width in (1366, 390, 320):
        page.set_viewport_size({'width': width, 'height': 768})
        page.reload()
        for panel, content in [('.basic-panel .settings', '#materialsRate'),
                               ('.basic-panel #reference-rules', '.reference-intro'),
                               ('.breakdown .round-help', '.round-help p')]:
            toggle = find(panel + ' > summary')
            toggle.press('Enter')
            expect(find(content)).to_be_visible()
            assert find(panel).evaluate('el => el.clientWidth >= el.parentElement.clientWidth - 2')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            if content == '#materialsRate':
                find(content).fill('9')
            toggle.press('Space')
            expect(find(content)).to_be_hidden()
        find('.settings > summary').press('Enter')
        expect(find('#materialsRate')).to_have_value('9')
        for expanded in ('true', 'false'):
            find('#edit-items').press('Enter')
            expect(find('#edit-items')).to_have_attribute('aria-expanded', expanded)
            expect(find('#edit-items .tool-icon')).to_be_visible()

    # Open either panel or both without destroying input or the reviewed result.
    for width in (1366, 390):
        page.set_viewport_size({'width': width, 'height': 768})
        page.reload()
        memo = page.evaluate('simpleText()')
        source = '品名\t数量\t単位\t売価金額\t備考\n交換作業費\t3\t人\t270000\t2日×3名'
        cases = [('import', memo, '#import-preview'), ('company', source, '#company-review')]
        for key, value, preview in cases:
            summary = find(f'#{key}-panel > summary')
            summary.click()
            assert find(f'#{key}-panel').bounding_box()['width'] == find('.basic-panel').bounding_box()['width']
            find(f'#{key}-text').fill(value)
            if key == 'import':
                find('#check-import').click()
            expect(find(preview)).to_be_visible()
            summary.click()
            expect(find(preview)).to_be_hidden()
        find('#company-panel > summary').click()
        find('#import-panel > summary').click()
        for key, value, preview in cases:
            expect(find(f'#{key}-text')).to_have_value(value)
            expect(find(preview)).to_be_visible()
            assert find(f'#{key}-panel').bounding_box()['width'] == find('.basic-panel').bounding_box()['width']
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    browser.close()
    print('PASS: 3 modes × 2 input states × 11 viewports, sticky badge, copy targets and panel state')
