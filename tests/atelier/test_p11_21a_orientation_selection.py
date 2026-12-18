"""P11-21A — étiquette au-dessus du cadre visible, texte horizontal, modèle intact."""
from test_p5_batch3_clipboard import app, save, trame  # noqa: F401

ANGLES = [0, 45, 90, 135, 180, 270, -30]


def creer(page, pid):
    page.evaluate("""async ([id, angles]) => {
      const U = DeckMaker.utils, p = await (await fetch('api/projets/'+id)).json();
      p.slides[0].elements = angles.map((a, i) => {
        const s = U.createElement(i % 3 === 0 ? 'shape' : i % 3 === 1 ? 'text' : 'image');
        s.elementId = 'rot-' + i; s.name = 'Masque - Rectangle ' + a; s.locked = true;
        s.layout = { x: 0.04 + (i % 4) * 0.24, y: 0.08 + Math.floor(i / 4) * 0.42, width: 0.18, height: 0.16, rotation: a };
        if (s.kind === 'image') s.content = { src: 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7', alt: 'pixel', fileName: 'p.gif' };
        return s;
      });
      const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
      if (!r.ok) throw new Error(await r.text());
    }""", [pid, ANGLES])


def mesures(page, eid):
    return page.evaluate("""(id) => {
      const n = document.querySelector('.dm-workspace-slide [data-dm-element-id="'+id+'"]');
      const body = n.querySelector('.dm-workspace-el__body').getBoundingClientRect();
      const tag = n.querySelector('.dm-workspace-el__tag').getBoundingClientRect();
      const lock = n.querySelector('.dm-workspace-el__lock').getBoundingClientRect();
      const rot = JSON.parse(document.querySelector('[data-dm-element-id="'+id+'"]').style.transform.match(/[-0-9.]+/) || 'null');
      return { tag, body, lock, horizontal: tag.width > tag.height, rotation: n.style.transform };
    }""", eid)


def test_indicateur_au_dessus_du_cadre(app):
    page, pid = app()
    creer(page, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=rot-0]")
    avant = save(page, pid)
    for i, angle in enumerate(ANGLES):
        eid = "rot-" + str(i)
        page.locator(f".dm-workspace-slide [data-dm-element-id={eid}]").click()
        m = mesures(page, eid)
        assert m["horizontal"], (angle, m)
        assert m["tag"]["y"] + m["tag"]["height"] <= m["body"]["y"] + 12, (angle, m)
        assert m["body"]["x"] - 12 <= m["tag"]["x"] <= m["body"]["x"] + m["body"]["width"] + 4, (angle, m)
        cx = m["lock"]["x"] + m["lock"]["width"] / 2
        cy = m["lock"]["y"] + m["lock"]["height"] / 2
        assert m["body"]["x"] - 4 <= cx <= m["body"]["x"] + m["body"]["width"] + 4, (angle, m)
        assert m["body"]["y"] - 4 <= cy <= m["body"]["y"] + m["body"]["height"] * 0.6, (angle, m)
        if angle in (0, 180):
            import os
            from pathlib import Path
            folder = Path(os.environ.get("TRAME_V153_DIR", "docs/verification/_v153"))
            folder.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(folder / f"indicateur-{angle}.png"), animations="disabled")
    assert save(page, pid)["slides"] == avant["slides"]
    assert page.locator(".dm-workspace-thumb .dm-workspace-el__tag").count() == 0


def test_rotation_souris_zoom_et_cadenas(app):
    """Rotation à la souris, indicateurs à 50/100/150 %, cadenas en haut à droite, modèle intact hors geste."""
    import os
    from pathlib import Path
    page, pid = app()
    page.evaluate("""async (id) => {
      const U = DeckMaker.utils, p = await (await fetch('api/projets/'+id)).json();
      const s = U.createElement('shape');
      s.elementId = 'rot-souris'; s.name = 'Masque - Rectangle'; s.locked = false;
      s.layout = { x: 0.32, y: 0.32, width: 0.28, height: 0.22, rotation: 0 };
      p.slides[0].elements = [s];
      const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
      if (!r.ok) throw new Error(await r.text());
    }""", pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=rot-souris]")
    node = page.locator(".dm-workspace-slide [data-dm-element-id=rot-souris]")
    zoom = page.locator('[aria-label="Niveau de zoom de la slide"]')
    zoom.select_option("1")
    node.click()
    avant = save(page, pid)
    node.click()
    folder = Path(os.environ.get("TRAME_V153_DIR", "docs/verification/_v153_cloture"))
    folder.mkdir(parents=True, exist_ok=True)

    def cadre():
        m = mesures(page, "rot-souris")
        assert m["horizontal"], m
        assert m["tag"]["y"] + m["tag"]["height"] <= m["body"]["y"] + 12, m
        return m

    for z in ("0.5", "1", "1.5"):
        zoom.select_option(z)
        node.click()
        cadre()
        page.screenshot(path=str(folder / f"zoom-{z.replace('.', '')}-avant.png"), animations="disabled")
    assert save(page, pid)["slides"] == avant["slides"]
    node.click()
    zoom.select_option("1")
    h = page.locator(".dm-workspace-handle--rotate").bounding_box()
    sx, sy = h["x"] + h["width"] / 2, h["y"] + h["height"] / 2
    page.keyboard.down("Alt")
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 160, sy + 120, steps=20)
    page.mouse.up()
    page.keyboard.up("Alt")
    tourne = save(page, pid)
    el, src = tourne["slides"][0]["elements"][0], avant["slides"][0]["elements"][0]
    assert abs(el["layout"]["rotation"]) > 8, el["layout"]
    for cle in ("x", "y", "width", "height"):
        assert abs(el["layout"][cle] - src["layout"][cle]) < 1e-6, (cle, el["layout"])
    assert el["locked"] is False and el["name"] == src["name"]
    node.click()
    cadre()
    page.get_by_role("tab", name="Format de la forme", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Verrouiller", exact=True).click()
    verrou = save(page, pid)
    assert verrou["slides"][0]["elements"][0]["locked"] is True
    assert verrou["slides"][0]["elements"][0]["layout"] == tourne["slides"][0]["elements"][0]["layout"]
    node.click()
    for z in ("0.5", "1", "1.5"):
        zoom.select_option(z)
        node.click()
        m = cadre()
        cx, cy = m["lock"]["x"] + m["lock"]["width"] / 2, m["lock"]["y"] + m["lock"]["height"] / 2
        droite = m["body"]["x"] + m["body"]["width"] - cx
        haut = cy - m["body"]["y"]
        assert 0 <= droite <= 28 and 0 <= haut <= 28, (z, m, droite, haut)
        page.screenshot(path=str(folder / f"zoom-{z.replace('.', '')}-cadenas.png"), animations="disabled")
    assert save(page, pid)["slides"] == verrou["slides"]
    assert page.locator(".dm-workspace-thumb .dm-workspace-el__tag").count() == 0
