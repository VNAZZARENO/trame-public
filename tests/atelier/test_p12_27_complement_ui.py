"""P12-27 — compléments Workspace : thème sombre, Devise sur colonne (C2), édition d'une très petite valeur (C3), tri automatique et
mise en forme conditionnelle sur les valeurs BRUTES, copier-coller, duplication, miniature, exports PDF réel et PowerPoint natif.
Données synthétiques."""
import io
import os
import shutil
import subprocess

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # lu à la construction de Settings du serveur de test (export désactivé par défaut)
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

from test_p12_27_unites_affichage_ui import (  # noqa: F401
    CAPTURES, RUBAN, atelier, capture, coller_dans, el_serveur, enregistrer, fmt, onglet, preparer, td, texte, trame, unite, valeur,
)

PUT = """async ([id, src]) => { const p = await (await fetch('api/projets/' + id)).json(); const s = p.slides[0];
  const t = s.elements.find(e => e.elementId === 'el-tab'); const next = (new Function('t', 'p', src))(t, p);
  if (next) s.elements = s.elements.map(e => e.elementId === 'el-tab' ? next : e);
  const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw Error(await r.text()); }"""


def recharger(page):
    page.reload()
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")


def put(page, pid, script):
    page.evaluate(PUT, [pid, script])
    recharger(page)


def colonne(page):
    return [texte(page, r, "c3") for r in ("r1", "r2", "r3")]


def lignes(page):
    return page.evaluate("() => [...document.querySelectorAll(\".dm-workspace-slide [data-dm-element-id='el-tab'] tr\")].map(tr => tr.querySelector('td,th').dataset.dmRow)")


def choisir_colonne(page):
    page.locator("[data-dm-element-id='el-tab'] td[data-dm-row='r0'][data-dm-col='c3']").click()
    td(page, "r3", "c3").click(modifiers=["Shift"])


def test_c2_devise_sur_colonne_garde_unite_et_decimales_propres(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    td(page, "r1", "c3").click()
    unite(page).select_option("M")
    for _ in range(2):
        page.locator(RUBAN).get_by_role("button", name="Ajouter une décimale", exact=True).click()
    assert colonne(page)[0] == "16,5469"
    for devise, attendu in (("currency", "16,5469 €"), ("number", "16,5469")):
        choisir_colonne(page)
        page.locator(RUBAN).locator("select[aria-label='Format de nombre']").select_option(devise)
        assert colonne(page)[0] == attendu and fmt(page, pid, "r1", "c3")["displayUnit"] == "M"
    enregistrer(page)
    assert valeur(page, pid, "r1", "c3") == 16546914.03


def test_c3_edition_tres_petite_valeur_sans_perte(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    petite = 1.2345678901234567e-12
    choisir_colonne(page)
    unite(page).select_option("k")
    enregistrer(page)
    put(page, pid, f"t.content.rows.find(r => r.rowKey === 'r1').cells.c3.value = {petite!r}; t.content.rows.find(r => r.rowKey === 'r2').cells.c3.value = 1.234;")
    for row, attendu, brut in (("r1", "0,0000000000012345678901234567", petite), ("r2", "1,2340", 1.234)):
        for touche in ("Escape", "Enter"):
            td(page, row, "c3").click()
            page.keyboard.press("F2")
            page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
            assert page.evaluate("document.activeElement.textContent") == attendu
            page.keyboard.press(touche)
        assert page.evaluate("([r]) => TrameAtelier.courant().getProject().slides[0].elements.find(e => e.elementId === 'el-tab').content.rows.find(x => x.rowKey === r).cells.c3.value", [row]) == brut
    coller_dans(page, "r2", "c3", "2,5")                                              # modification volontaire
    enregistrer(page)
    assert [valeur(page, pid, r, "c3") for r in ("r1", "r2")] == [petite, 2.5]


def test_tri_et_regle_sur_valeurs_brutes_theme_miniature_exports(atelier, tmp_path):  # noqa: F811
    page, pid = atelier
    preparer(page)
    choisir_colonne(page)
    unite(page).select_option("M")
    enregistrer(page)
    # deux valeurs différentes affichées « 16,55 » : le tri et la règle de comparaison les distinguent
    put(page, pid, """const v = {r1: 16546914.03, r2: 16547000, r3: 2000000};
      t.content.rows.forEach(r => { if (r.rowKey in v) r.cells.c3.value = v[r.rowKey]; });
      t.content.sort = {headerRows: ['r0']};
      t.style.conditionalRules = [{id: 'cf1', type: 'threshold', enabled: true, columnKey: 'c3', op: 'gt', a: 16546950, b: null, unit: 'plain',
        scope: 'cell', style: {fill: '#FF0000', color: null, bold: false}}];""")
    put(page, pid, "const r = DeckMaker.workspace.tableSort.planAuto(t, {columnKey: 'c3', direction: 'desc'}); if (!r.ok) throw Error(r.message); return r.element;")
    assert lignes(page)[1:] == ["r2", "r1", "r3"] and [texte(page, r, "c3") for r in ("r2", "r1", "r3")] == ["16,55", "16,55", "2,00"]
    fond = {r: td(page, r, "c3").evaluate("n => n.style.backgroundColor") for r in ("r1", "r2")}
    assert fond["r2"] == "rgb(255, 0, 0)" and fond["r1"] != "rgb(255, 0, 0)", fond
    miniature = page.locator(".dm-workspace-thumb__frame td[data-dm-row='r1'][data-dm-col='c3']").first
    assert miniature.inner_text().strip() == "16,55"
    capture(page, "p12_27_tri_regle_M.png")
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    td(page, "r1", "c3").click()
    capture(page, "p12_27_theme_sombre.png")
    page.evaluate("document.documentElement.setAttribute('data-theme', 'light')")
    # exports : mêmes textes que le Workspace, aucun suffixe, projet intact
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    base = page.url.split("/projets/")[0]
    dossier = CAPTURES or tmp_path
    dossier.mkdir(parents=True, exist_ok=True)
    rep = page.request.post(f"{base}/api/projets/{pid}/export.pptx", data={"revision": p["trame"]["revision"], "confirmations": []})
    assert rep.ok, rep.text()
    (dossier / "p12_27_export.pptx").write_bytes(rep.body())
    from pptx import Presentation
    tables = [sh.table for s in Presentation(io.BytesIO(rep.body())).slides for sh in s.shapes if sh.has_table]
    cellules = [c.text_frame.text for t in tables for row in t.rows for c in row.cells]
    assert cellules.count("16,55") == 2 and "2,00" in cellules and not any(c.endswith((" M", " k", " Md")) for c in cellules), cellules
    rep = page.request.post(f"{base}/api/projets/{pid}/export.pdf", data={"revision": p["trame"]["revision"], "masquees": "exclure"})
    assert rep.ok, rep.text()
    pdf = dossier / "p12_27_export.pdf"
    pdf.write_bytes(rep.body())
    outil = shutil.which("pdftotext")
    assert outil, "pdftotext indisponible"
    contenu = subprocess.run([outil, "-layout", str(pdf), "-"], check=True, capture_output=True).stdout.decode("utf-8", "replace")
    assert contenu.count("16,55") == 2 and "2,00" in contenu and "16 546 914" not in contenu, contenu[:600]
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)["slides"] == p["slides"]


def test_copier_coller_et_duplication_gardent_l_unite(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    td(page, "r1", "c3").click()
    unite(page).select_option("M")
    td(page, "r1", "c3").click()
    page.keyboard.press("Control+c")
    td(page, "r3", "c3").click()
    page.keyboard.press("Control+v")
    assert texte(page, "r3", "c3") == "16,55" and fmt(page, pid, "r3", "c3")["displayUnit"] == "M"   # dans le même tableau
    enregistrer(page)
    assert valeur(page, pid, "r3", "c3") == 16546914.03
    # duplication de la slide : le tableau copié (« autre tableau ») garde unité et valeur ; collage vers lui
    page.locator(".dm-workspace-thumb").first.click()
    page.keyboard.press("Control+d")
    page.wait_for_function("() => TrameAtelier.courant().getProject().slides.length === 2")
    copie = page.evaluate("""() => { const e = TrameAtelier.courant().getProject().slides[1].elements.find(x => x.kind === 'table');
      const r = e.content.rows.find(x => x.rowKey === 'r1'); return [r.cells.c3.value, (e.style.cellStyles.r1.c3.format || {}).displayUnit]; }""")
    assert copie == [16546914.03, "M"], copie
    page.locator(".dm-workspace-thumb").first.click()
    td(page, "r1", "c3").click()
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-thumb").nth(1).click()
    cible = page.locator(".dm-workspace-slide td[data-dm-row='r2'][data-dm-col='c3']")
    cible.click()
    page.keyboard.press("Control+v")
    assert cible.inner_text().strip() == "16,55"
