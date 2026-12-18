"""P11-35 : rendu réel, 56 slides synthétiques, aucune source de production."""
import json
import os
from base64 import b64decode
from pathlib import Path

from playwright.sync_api import expect

from test_p9_09_controle_global import SETUP, SPECS, app, trame  # noqa: F401


def test_p11_35_ergonomie(app):
    folder = Path(os.environ["TRAME_P11_35_DIR"])
    page, pid = app()
    errors, excel = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: excel.append(r.url) if "/api/excel" in r.url else None)
    page.evaluate(SETUP, [pid, SPECS + [[] for _ in range(53)]])
    original = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    before_css = (folder / "avant.css").read_text(encoding="utf-8")
    page.route("**/automation-control.css*", lambda route: route.fulfill(body=before_css, content_type="text/css"))

    def open_control():
        page.reload()
        page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
        page.get_by_role("tab", name="Accueil", exact=True).click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Contrôle des automatisations", exact=True).click()
        page.wait_for_function("!document.querySelector('.dm-ac-busy')")
        expect(page.locator(".dm-ac-card")).to_have_count(56)

    def theme(value):
        page.evaluate("v => document.documentElement.setAttribute('data-theme', v)", value)

    def counters():
        return page.locator(".dm-ac-count").evaluate_all("els => els.map(e => [e.dataset.count, e.textContent, e.title, e.getAttribute('aria-label')])")

    open_control()
    old_counts = counters()
    baseline = page.locator(".dm-ac-dialog").bounding_box()
    preview = page.locator(".dm-xl-preview__frame").first.bounding_box()
    aspect = preview["width"] / preview["height"]
    for mode in ("light", "dark"):
        theme(mode)
        page.screenshot(path=str(folder / f"avant-{mode}.png"), animations="disabled")
    page.unroute("**/automation-control.css*")
    open_control()
    assert counters() == old_counts
    assert page.locator(".dm-ac-total").inner_text().split() == ["3", "0", "2"]
    box = page.locator(".dm-ac-dialog")
    cards = box.locator(".dm-ac-card")
    after = box.bounding_box()
    assert after["width"] > baseline["width"] and after["height"] < baseline["height"]
    expect(cards.nth(2).locator("[data-act=detail]")).to_be_disabled()
    metrics = {"baseline": baseline, "after": after, "cases": []}
    for mode in ("light", "dark"):
        theme(mode)
        page.screenshot(path=str(folder / f"apres-{mode}.png"), animations="disabled")
        # A real engine is used above. This separate rendering fixture exercises large counts,
        # pending and neutral without changing the engine or the application's project.
        rendered = page.evaluate("""() => {
          const el = document.createElement('div'); el.className = 'dm-ac-total';
          el.innerHTML = DeckMaker.automationControl.countersHtml({ok:123, warning:456, error:789, neutral:10, pending:2});
          document.querySelector('.dm-ac-body').prepend(el);
          const result = [...el.children].map(c => {
            const s = getComputedStyle(c), i = getComputedStyle(c.querySelector('i'));
            return {kind:c.dataset.count, text:c.textContent, border:s.borderColor, color:s.color,
              background:s.backgroundColor, icon:i.color, overflow:c.scrollWidth > c.clientWidth};
          });
          return result;
        }""")
        assert [x["text"] for x in rendered] == ["123", "456", "789", "12"]
        assert [x["border"] for x in rendered] == ["rgb(18, 183, 106)", "rgb(247, 144, 9)", "rgb(240, 68, 56)", "rgb(152, 162, 179)"]
        assert all(x["icon"] == x["border"] and not x["overflow"] for x in rendered)
        assert len({x["color"] for x in rendered}) == len({x["background"] for x in rendered}) == 1
        page.locator(".dm-ac-body > .dm-ac-total").screenshot(path=str(folder / f"pastilles-3-chiffres-{mode}.png"))
        page.locator(".dm-ac-body > .dm-ac-total").evaluate("e => e.remove()")
        close_style = box.locator("[data-act=close]").evaluate("e => ({background:getComputedStyle(e).backgroundColor,color:getComputedStyle(e).color})")
        channels = close_style["background"].removeprefix("rgb(").removesuffix(")").split(", ")
        assert max(map(int, channels)) - min(map(int, channels)) < 30
        assert close_style["background"] != close_style["color"]

        cards.nth(0).locator("[data-act=detail]").click()
        # Resize with the detail open; zoom emulation preserves a physical screen of 1600x1000.
        cdp = page.context.new_cdp_session(page)
        cases = [(1920,1080,1), (1600,1000,1), (1280,720,1), (1024,768,1),
                 (760,900,1), (640,640,1), (420,760,1), (1600,1000,.8),
                 (1600,1000,1.25), (1600,1000,1.5)]
        for width, height, zoom in cases:
            css_w, css_h = round(width / zoom), round(height / zoom)
            cdp.send("Emulation.setDeviceMetricsOverride", {"width":css_w, "height":css_h, "deviceScaleFactor":zoom, "mobile":False})
            page.wait_for_timeout(120)
            check = box.evaluate("""e => {
              const b=e.getBoundingClientRect(), body=e.querySelector('.dm-ac-body'), grid=e.querySelector('.dm-ac-grid'),
                d=e.querySelector('.dm-ac-detail-row'), dr=d.getBoundingClientRect(), gr=grid.getBoundingClientRect(),
                cards=[...e.querySelectorAll('.dm-ac-card')], selected=cards[0], row=cards.filter(c=>Math.abs(c.offsetTop-selected.offsetTop)<4),
                last=row.at(-1), next=d.nextElementSibling, close=e.querySelector('[data-act=close]').getBoundingClientRect();
              return {width:b.width,height:b.height,x:b.x,y:b.y,viewport:[innerWidth,innerHeight],
                columns:getComputedStyle(grid).gridTemplateColumns.split(' ').length,
                overflow:body.scrollWidth>body.clientWidth+1, scroll:body.scrollHeight>body.clientHeight,
                detailCount:e.querySelectorAll('.dm-ac-detail-row').length,detailFor:d.dataset.detailFor,
                fullWidth:Math.abs(dr.width-gr.width)<2,underRow:dr.top>=last.getBoundingClientRect().bottom-1,
                following:!next||next.getBoundingClientRect().top>=dr.bottom-1,
                closeVisible:close.left>=0&&close.right<=innerWidth&&close.top>=0&&close.bottom<=innerHeight,
                preview:cards[0].querySelector('.dm-xl-preview__frame').getBoundingClientRect().toJSON()};
            }""")
            metrics["cases"].append({"theme":mode,"screen":[width,height],"zoom_emulated":zoom,**check})
            assert abs(check["width"] - css_w * .9) < 2 and check["height"] <= css_h * .8 + 1
            assert abs(check["x"] - (css_w-check["width"])/2) < 2
            assert abs(check["y"] - (css_h-check["height"])/2) < 2
            assert not check["overflow"] and check["scroll"] and check["closeVisible"]
            assert check["detailCount"] == 1 and check["fullWidth"] and check["underRow"] and check["following"]
            assert check["detailFor"] == cards.nth(0).get_attribute("data-slide")
            assert abs(check["preview"]["width"] / check["preview"]["height"] - aspect) < .01
            if width in (420, 1280):
                # Playwright's screenshot helper restores its context viewport after direct CDP
                # emulation. Capture through the same CDP session to retain the measured size.
                png = b64decode(cdp.send("Page.captureScreenshot", {"format":"png"})["data"])
                assert int.from_bytes(png[16:20], "big") == width
                assert int.from_bytes(png[20:24], "big") == height
                (folder / f"apres-{width}-{mode}.png").write_bytes(png)
        cdp.send("Emulation.clearDeviceMetricsOverride")
        cdp.detach()
        page.wait_for_timeout(120)
        cards.nth(1).locator("[data-act=detail]").click()
        expect(box.locator(".dm-ac-detail-row")).to_have_count(1)
        expect(box.locator(".dm-ac-detail-row")).to_have_attribute("data-detail-for", cards.nth(1).get_attribute("data-slide"))
        box.locator("[data-act=detail-close]").click()
        expect(box.locator(".dm-ac-detail-row")).to_have_count(0)
        body = box.locator(".dm-ac-body")
        body.evaluate("e => e.scrollTop = e.scrollHeight")
        expect(cards.nth(55)).to_be_in_viewport()
        body.evaluate("e => e.scrollTop = 0")
    assert max(x["columns"] for x in metrics["cases"]) >= 6
    assert min(x["columns"] for x in metrics["cases"]) == 1
    assert counters() == old_counts
    box.locator("[data-act=close]").click()
    expect(box).to_have_count(0)
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid) == original
    assert not errors and not excel
    metrics.update({"counts_unchanged":True,"project_unchanged":True,"javascript_errors":errors,"excel_requests":excel,
                    "zoom_method":"CDP: CSS viewport=screen/zoom, deviceScaleFactor=zoom; no native browser shortcut"})
    (folder / "mesures.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
