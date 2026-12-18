"""P12-22 — robustesse critique des manipulations de tableaux, dans le VÉRITABLE Workspace (Edge, serveur TRAME isolé,
données synthétiques, faux DataLoader local). Suite permanente, complément de tests/p12_22_robustesse_tableaux.js (moteur).

Gestes réels : grille d'insertion, saisie au clavier, menu contextuel, ruban, Ctrl+C / Ctrl+X / Ctrl+V, collage spécial,
Ctrl+Z / Ctrl+Y, Ctrl+S, F5. Après CHAQUE geste, INVARIANTS (page) : projet valide, aucune erreur JavaScript, structure du
DOM = modèle, police rendue = police du modèle (× facteur de compaction, qui n'est < 1 que s'il libère de la place), hauteurs
rendues = modèle, autres tableaux intacts. Captures dans P12_22_OUT (défaut : dossier temporaire).
Relancer : python -m pytest tests/atelier/test_p12_22_robustesse_tableaux.py -q (verrou navigateur partagé recommandé).
"""
import io
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401

OUT = Path(os.environ.get('P12_22_OUT') or Path(tempfile.gettempdir()) / 'p12_22_robustesse')
OUT.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------------------------------------ invariants (page)
INVARIANTS = r"""(gardes) => {
  const ws = TrameAtelier.courant(), p = ws.getProject(), U = DeckMaker.utils, T = DeckMaker.workspace.tables, pb = [];
  const v = U.validateProject(p); if (!v.ok) pb.push('projet invalide : ' + (v.errors || []).slice(0, 3).join(' | '));
  const slide = document.querySelector('.dm-workspace-slide'), sc = slide.getBoundingClientRect().width / 960;
  const cur = p.slides.find(s => s.slideId === ws.getSelection().slideId);
  const tables = p.slides.flatMap(s => s.elements.filter(e => e.kind === 'table').map(e => ({ e, here: s === cur })));
  const ids = tables.map(t => t.e.elementId); if (new Set(ids).size !== ids.length) pb.push('identifiants de tableaux dupliqués');
  const bids = tables.flatMap(t => t.e.bindings.map(b => b.bindingId)); if (new Set(bids).size !== bids.length) pb.push('liaisons dupliquées');
  for (const { e, here } of tables) {
    const id = e.elementId, rows = e.content.rows, cols = e.content.columns, rk = rows.map(r => r.rowKey), ck = cols.map(c => c.columnKey);
    if (new Set(rk).size !== rk.length || new Set(ck).size !== ck.length) pb.push(id + ' : clés dupliquées');
    rows.forEach(r => { if (Object.keys(r.cells).sort().join() !== ck.slice().sort().join()) pb.push(id + ' : cellules incohérentes ' + r.rowKey); });
    const fit = T.rowLayout(e, Math.max(0, e.layout.height * 540 - T.frameBorderInsetPt(e)));
    if (fit.k < 1) {   // une police n'est réduite que si cela libère de la place
      const rs = r => ((e.style.rowStyles || {})[r.rowKey] || {}).heightPt || 0, a = T.naturalHeights(e), b = T.naturalHeights(e, fit.pad, fit.hx, fit.k);
      const full = a.narrow ? Infinity : rows.reduce((s, r) => s + Math.max(rs(r), a.rows[r.rowKey]), 0), now = rows.reduce((s, r) => s + Math.max(rs(r), b.rows[r.rowKey]), 0);
      if (!(now < full - 1e-6)) pb.push(id + ' : police réduite (k=' + fit.k + ') sans gain — blocage typographique');
    }
    if (gardes && gardes.k1 && gardes.k1.includes(id) && fit.k !== 1) pb.push(id + ' : police compactée (k=' + fit.k + ') alors que le cadre suffit');
    if (!here) continue;
    const n = slide.querySelector('[data-dm-element-id="' + id + '"]'); if (!n) { pb.push(id + ' : absent du DOM'); continue; }
    const trs = [...n.querySelectorAll('tbody tr')]; if (trs.length !== rows.length) pb.push(id + ' : ' + trs.length + ' lignes rendues / ' + rows.length);
    const mm = T.mergeMap(e.content), covered = Object.keys(mm.covered).length;
    if (n.querySelectorAll('td').length !== rows.length * cols.length - covered) pb.push(id + ' : nombre de cellules rendues incohérent');
    const fs = e.style.fontSizePt || 11;
    n.querySelectorAll('td').forEach(td => {
      const own = ((e.style.cellStyles || {})[td.dataset.dmRow] || {})[td.dataset.dmCol] || {};
      const want = T.fitSize(typeof own.fontSizePt === 'number' ? own.fontSizePt : fs, fit.k), got = parseFloat(getComputedStyle(td).fontSize) * 0.75 / (sc * 0.75);
      if (Math.abs(got - want) > 0.06) pb.push(id + ' ' + td.dataset.dmRow + '|' + td.dataset.dmCol + ' : police rendue ' + got.toFixed(2) + ' pt / modèle ' + want);
    });
    const shown = DeckMaker.workspace.tableStructure.displayedRowHeights(e, 540);
    trs.forEach((tr, i) => { const h = tr.getBoundingClientRect().height / sc; if (Math.abs(h - shown[rk[i]]) > 0.6) pb.push(id + ' ligne ' + (i + 1) + ' : rendue ' + h.toFixed(2) + ' pt / modèle ' + shown[rk[i]].toFixed(2)); });
  }
  return pb;
}"""
ETAT = """eid => { const p = TrameAtelier.courant().getProject(), e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid); return e ? JSON.parse(JSON.stringify(e)) : null; }"""


class Banc:
    """Gestes réels + invariants après chacun ; journal des opérations (reproductible) et captures."""

    def __init__(self, page, pid, nom):
        self.page, self.pid, self.nom, self.journal, self.k1, self.n = page, pid, nom, [], [], 0
        self.erreurs = []
        page.on('pageerror', lambda e: self.erreurs.append(str(e)))

    def verifier(self, geste):
        self.n += 1
        pb = self.page.evaluate(INVARIANTS, {'k1': self.k1})
        self.journal.append({'n': self.n, 'geste': geste, 'problemes': pb, 'toasts': self.toasts()})
        assert not self.erreurs, f'{self.nom} — erreur JavaScript après « {geste} » : {self.erreurs}'
        assert not pb, f'{self.nom} — invariants violés après « {geste} » (geste {self.n}) : {pb}'

    def toasts(self):
        return self.page.locator('.dm-workspace-toast__msg').all_inner_texts()

    def vider(self):
        self.page.locator('.dm-workspace-toast').evaluate_all('xs=>xs.forEach(x=>x.remove())')

    def capture(self, nom):
        self.page.screenshot(path=str(OUT / f'{self.nom}_{nom}.png'), animations='disabled')

    def fin(self):
        (OUT / f'{self.nom}_journal.json').write_text(json.dumps(self.journal, ensure_ascii=False, indent=1), encoding='utf-8')

    # --- gestes
    def td(self, eid, rk, ck):
        return self.page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='{ck}']")

    def inserer(self, c=3, r=4):
        self.page.locator('.dm-workspace-canvas').click(position={"x": 5, "y": 5})
        self.page.get_by_role("tab", name="Insertion", exact=True).click()
        self.page.locator('.dm-workspace-ribbon').get_by_role('button', name='Tableau', exact=True).click()
        self.page.locator(f".dm-tablegrid__cell[data-c='{c}'][data-r='{r}']").click()
        eid = self.page.evaluate("()=>TrameAtelier.courant().getSelection().elementId")
        self.verifier(f'insérer un tableau {c}×{r}')
        return eid

    def deplacer(self, eid, dx, dy):
        self.td(eid, 'r1', 'c1').click()
        h = self.page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] .dm-workspace-handle--move").first.bounding_box()
        x, y = h['x'] + h['width'] / 2, h['y'] + h['height'] / 2
        self.page.mouse.move(x, y); self.page.mouse.down(); self.page.mouse.move(x + dx / 2, y + dy / 2, steps=4); self.page.mouse.move(x + dx, y + dy, steps=4); self.page.mouse.up()
        self.verifier(f'déplacer {eid}')

    def saisir(self, eid, rk, ck, texte):
        self.td(eid, rk, ck).click(); self.page.keyboard.type(str(texte)); self.page.keyboard.press('Enter')
        self.verifier(f'saisir {texte!r} en {rk}|{ck}')

    def plage(self, eid, a, b):
        self.td(eid, *a).click(); self.td(eid, *b).click(modifiers=['Shift'])

    def structure(self, eid, rk, ck, libelle, confirmer=False):
        self.td(eid, rk, ck).click(); self.td(eid, rk, ck).click(button='right')
        menu = self.page.locator('.dm-workspace-menu:not([aria-hidden=true])')
        menu.locator('.dm-workspace-menu__label').filter(has_text='Lignes et colonnes').first.hover()
        item = self.page.locator('.dm-workspace-menu:not([aria-hidden=true]) button').filter(has_text=libelle).first
        item.wait_for(); self.page.wait_for_timeout(120)
        if item.is_disabled():
            raison = item.get_attribute('title'); self.page.keyboard.press('Escape'); self.page.keyboard.press('Escape')
            self.verifier(f'{libelle} refusé : {raison}')
            return raison
        item.click()
        if confirmer:
            self.page.get_by_role('button', name='Supprimer les valeurs').click()
        self.verifier(f'{libelle} ({rk}|{ck})')
        return None

    def taille(self, valeur, geste):
        self.page.get_by_role("tab", name="Accueil", exact=True).click()
        champ = self.page.locator(".dm-workspace-ribbon input[aria-label='Taille de police (saisie)']").first
        champ.click(); champ.fill(str(valeur)); champ.press('Enter')
        self.verifier(f'taille {valeur} pt — {geste}')

    def ruban_taille(self):
        self.page.get_by_role("tab", name="Accueil", exact=True).click()
        return self.page.locator(".dm-workspace-ribbon input[aria-label='Taille de police (saisie)']").first.input_value()

    def raccourci(self, touches, geste):
        self.page.keyboard.press(touches); self.page.wait_for_timeout(150); self.verifier(geste)

    def copier(self, eid, a, b, how='clavier'):
        self.plage(eid, a, b); self.vider()
        if how == 'clavier':
            self.page.keyboard.press('Control+c')
        elif how == 'menu':
            self.td(eid, *b).click(button='right')
            self.page.locator('.dm-workspace-menu:not([aria-hidden=true])').get_by_role('menuitem', name='Copier', exact=True).click()
        else:
            self.page.get_by_role("tab", name="Accueil", exact=True).click()
            self.page.locator('.dm-workspace-ribbon').get_by_role('button', name='Copier', exact=True).first.click()
        self.page.wait_for_timeout(200)
        self.verifier(f'copier {eid} {a}:{b} ({how})')
        return self.toasts()

    def coller(self, eid, rk, ck, how='clavier', cible=None):
        self.td(eid, rk, ck).click()
        if cible:
            self.td(eid, *cible).click(modifiers=['Shift'])
        self.vider()
        if how == 'clavier':
            self.page.keyboard.press('Control+v')
        elif how == 'menu':
            self.td(eid, rk, ck).click(button='right')
            self.page.locator('.dm-workspace-menu:not([aria-hidden=true])').get_by_role('menuitem', name='Coller', exact=True).click()
        elif how == 'ruban':
            self.page.get_by_role("tab", name="Accueil", exact=True).click()
            self.page.locator('.dm-workspace-paste__main').click()
        elif how.startswith('options:'):   # menu « Options de collage » du ruban : lit le presse-papiers Windows (contenu externe)
            self.page.get_by_role("tab", name="Accueil", exact=True).click()
            self.page.locator('[aria-label="Options de collage"]').first.click()
            item = self.page.locator('.dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item', has=self.page.locator('.dm-workspace-menu__label', has_text=how[8:]))
            expect(item).to_be_enabled()
            item.click()
        else:   # collage spécial : Ctrl+Alt+V (presse-papiers interne du Workspace) puis le mode (libellé du dialogue)
            self.page.keyboard.press('Control+Alt+v')
            dlg = self.page.locator('[role=dialog]')
            try:
                dlg.get_by_role('button', name=how, exact=True).first.click(timeout=5000)
            except Exception:
                self.capture('dialogue_absent')
                raise AssertionError(f'collage spécial « {how} » indisponible : dialogue {dlg.all_inner_texts()} ; notifications {self.toasts()}')
        expect(self.page.locator('.dm-workspace-toast').last).to_be_visible()
        msgs = self.toasts()
        self.verifier(f'coller dans {eid} {rk}|{ck} ({how}) → {msgs}')
        return msgs

    def ribbon_btn(self, onglet, nom, geste):
        self.page.get_by_role("tab", name=onglet, exact=True).click()
        self.page.locator('.dm-workspace-ribbon').get_by_role('button', name=nom, exact=True).first.click()
        self.verifier(geste)

    def annuler(self, n=1):
        for _ in range(n): self.page.locator('[data-ref=btnUndo]').click()
        self.verifier(f'annuler ×{n}')

    def retablir(self, n=1):
        for _ in range(n): self.page.locator('[data-ref=btnRedo]').click()
        self.verifier(f'rétablir ×{n}')

    def enregistrer(self):
        p = save(self.page, self.pid); self.verifier('enregistrer (Ctrl+S)'); return p

    def f5(self):
        self.page.reload(); self.page.wait_for_selector('.dm-workspace-slide'); self.verifier('F5')

    def cles(self, eid):
        e = self.etat(eid)
        return [r['rowKey'] for r in e['content']['rows']], [c['columnKey'] for c in e['content']['columns']]

    def etat(self, eid):
        return self.page.evaluate(ETAT, eid)

    def slide(self, i):
        self.page.locator('.dm-workspace-thumbs [data-dm-slide-id]').nth(i).click(); self.page.wait_for_timeout(250); self.verifier(f'aller à la slide {i + 1}')


def valeurs(e):
    return [[r['cells'][c['columnKey']]['value'] for c in e['content']['columns']] for r in e['content']['rows']]


def regler(page, pid, js):
    page.evaluate("""async ([id, src]) => { const p = await (await fetch('api/projets/' + id)).json();
      (new Function('p', src))(p);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, js])
    page.reload(); page.wait_for_selector('.dm-workspace-slide')


def deux_tableaux(b):
    """Deux tableaux 3 × 4 insérés par la grille et saisis au clavier, puis placés côte à côte en haut de la slide
    (positions seules réglées dans le projet : de la place pour grandir sans se chevaucher)."""
    a = b.inserer()
    for rk, ck, t in [('r1', 'c1', 'd'), ('r1', 'c2', 'z'), ('r2', 'c1', 'dzq'), ('r2', 'c2', 'dq'), ('r2', 'c3', 'q')]:
        b.saisir(a, rk, ck, t)
    t2 = b.inserer()
    for rk, ck, t in [('r1', 'c1', 1), ('r1', 'c2', 5), ('r1', 'c3', 5)]:
        b.saisir(t2, rk, ck, t)
    save(b.page, b.pid)
    regler(b.page, b.pid, f"const s=p.slides[0];s.elements.find(e=>e.elementId==='{a}').layout=Object.assign(s.elements.find(e=>e.elementId==='{a}').layout,{{x:.02,y:.04}});"
                          f"s.elements.find(e=>e.elementId==='{t2}').layout=Object.assign(s.elements.find(e=>e.elementId==='{t2}').layout,{{x:.52,y:.04}});")
    b.verifier('tableaux placés côte à côte')
    return a, t2


# ======================================================================================== BUG CRITIQUE N° 1
@pytest.mark.parametrize('fenetre', [(2560, 1440), (1600, 1000)])
def test_bug1_insertion_police_intacte_et_modifiable(app, fenetre):
    """Écran large (arrondis DOM) : insertion de lignes et colonnes au menu contextuel → police intacte, ruban efficace,
    réécriture du contenu, Undo/Redo, sauvegarde, F5. Avant correction : police à 2 pt (k = 0,01) à 2560 px."""
    page, pid = app()
    page.set_viewport_size({"width": fenetre[0], "height": fenetre[1]})
    b = Banc(page, pid, f'bug1_{fenetre[0]}')
    try:
        a = b.inserer()
        b.k1.append(a)   # cadre toujours suffisant dans ce scénario : aucune compaction admise
        for rk, ck, t in [('r1', 'c1', 'd'), ('r1', 'c2', 'z'), ('r2', 'c1', 'dzq'), ('r2', 'c2', 'dq'), ('r2', 'c3', 'q')]:
            b.saisir(a, rk, ck, t)
        b.capture('1_avant_insertion')
        avant = b.etat(a)
        b.structure(a, 'r2', 'c2', 'Insérer une ligne en dessous'); b.capture('2_apres_ligne')
        b.structure(a, 'r2', 'c2', 'Insérer une colonne à droite'); b.capture('3_apres_colonne')
        b.structure(a, 'r1', 'c1', 'Insérer une ligne au-dessus')
        b.structure(a, 'r1', 'c1', 'Insérer une colonne à gauche')
        apres = b.etat(a)
        for r in avant['content']['rows']:   # contenus et styles des cellules existantes conservés
            for c in avant['content']['columns']:
                assert apres['content']['rows'][[x['rowKey'] for x in apres['content']['rows']].index(r['rowKey'])]['cells'][c['columnKey']]['value'] == r['cells'][c['columnKey']]['value']
        assert apres['style']['fontSizePt'] == avant['style']['fontSizePt'] == 11
        # police modifiable au ruban : tableau entier (Alt + clic), puis une cellule
        b.td(a, 'r2', 'c2').click(modifiers=['Alt']); b.taille(16, 'tableau entier')
        assert b.etat(a)['style']['fontSizePt'] == 16 and b.ruban_taille() == '16'
        b.td(a, 'r2', 'c1').click(); b.taille(9, 'cellule r2|c1')
        assert b.ruban_taille() == '9'
        b.capture('4_police_modifiee')
        # effacer et réécrire
        b.td(a, 'r2', 'c2').click(); b.raccourci('Delete', 'effacer r2|c2'); b.saisir(a, 'r2', 'c2', 'Nouveau texte')
        b.saisir(a, 'r5', 'c3', 12.5)
        b.capture('5_reecriture')
        b.annuler(4); b.retablir(4)
        p = b.enregistrer(); b.f5(); b.capture('6_apres_F5')
        e = b.etat(a)
        assert e['style']['fontSizePt'] == 16 and e['style']['cellStyles']['r2']['c1']['fontSizePt'] == 9
        # après F5 : nouvelle insertion, police toujours modifiable
        b.structure(a, 'r5', 'c3', 'Insérer une ligne en dessous')
        b.td(a, 'r1', 'c1').click(modifiers=['Alt']); b.taille(12, 'tableau entier après F5')
        assert b.etat(a)['style']['fontSizePt'] == 12
        page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')"); b.capture('7_sombre')
        page.evaluate("document.documentElement.setAttribute('data-theme', 'light')"); b.capture('8_clair')
    finally:
        b.fin()


def test_bug1_tableau_deja_corrompu_se_lit_normalement(app):
    """Projet enregistré AVANT correction (hauteurs imposées dépassant le cadre de quelques centièmes) : police pleine à
    l'ouverture, ruban à la bonne taille, modification de taille efficace ; aucune réécriture silencieuse du modèle."""
    page, pid = app([{"rows": 5, "cols": 3, "layout": {"x": .1, "y": .1, "width": .5, "height": .3746, "rotation": 0}}])
    regler(page, pid, "const e=p.slides[0].elements[0];e.style.border={widthPt:.75,dash:'solid',inner:'all',outer:true};e.style.fontSizePt=11;"
                      "const inner=e.layout.height*540-.75;e.style.rowStyles={};e.content.rows.forEach(r=>{e.style.rowStyles[r.rowKey]={heightPt:Math.round((inner/5+.012)*1e4)/1e4};});")
    b = Banc(page, pid, 'bug1_corrompu')
    try:
        b.k1.append('t0')
        b.verifier('ouverture du projet corrompu')
        b.td('t0', 'r1', 'c1').click()
        assert b.ruban_taille() == '11'
        b.capture('ouverture')
        modele = b.etat('t0')['style']['rowStyles']
        b.td('t0', 'r1', 'c1').click(modifiers=['Alt']); b.taille(14, 'tableau entier')
        assert b.etat('t0')['style']['rowStyles'] == modele, 'hauteurs réécrites en silence'
        b.capture('taille_14')
    finally:
        b.fin()


# ======================================================================================== BUG CRITIQUE N° 2
def test_bug2_collage_entre_tableaux_quadrillages_differents(app):
    """Deux tableaux de la même slide et un troisième sur une autre slide, quadrillages différents : collage dans les deux
    sens, même tableau, autre slide, au clavier, au menu et au ruban ; seules les cellules de destination changent."""
    page, pid = app()
    b = Banc(page, pid, 'bug2_quadrillages')
    try:
        a, t2 = deux_tableaux(b)
        regler(page, pid, f"const s=p.slides[0],A=s.elements.find(e=>e.elementId==='{a}');A.style.border=null;"
                          f"const B=s.elements.find(e=>e.elementId==='{t2}');B.style.cellStyles={{r1:{{c1:{{background:'#D5A6BD',highlightColor:'#F1C232'}},c2:{{background:'#D5A6BD'}},c3:{{background:'#D5A6BD'}}}}}};"
                          f"const C=JSON.parse(JSON.stringify(A));C.elementId='autre-slide';C.name='Sur slide 2';C.bindings=[];C.content.rows.forEach(r=>Object.values(r.cells).forEach(c=>{{c.bindingId=null;}}));"
                          "C.style.border={widthPt:2.25,dash:'solid',inner:'all',outer:true};const s2=DeckMaker.utils.createBlankSlide();s2.elements=[C];p.slides.push(s2);")
        b.verifier('projet préparé (A sans quadrillage, B rose surligné, C épais sur la slide 2)')
        b.capture('0_depart')
        avant_a, avant_b = b.etat(a), b.etat(t2)
        b.copier(t2, ('r1', 'c1'), ('r1', 'c3'))
        assert b.etat(t2) == avant_b, 'la copie a modifié le tableau source'
        m = b.coller(a, 'r4', 'c1'); assert m == ['Plage collée : 1 × 3.'], m
        e = b.etat(a)
        assert valeurs(e)[3] == [1, 5, 5] and e['style'].get('border') is None
        assert all(x == y for i, (x, y) in enumerate(zip(valeurs(e), valeurs(avant_a))) if i != 3), 'cellules hors destination modifiées'
        assert e['layout'] == avant_a['layout'] and e['style'].get('rowStyles') == avant_a['style'].get('rowStyles')
        assert e['style']['cellStyles']['r4']['c1']['background'] == '#D5A6BD' and 'borders' not in e['style']['cellStyles']['r4']['c1']
        b.capture('1_B_vers_A')
        b.copier(a, ('r1', 'c1'), ('r2', 'c2'), 'menu'); m = b.coller(t2, 'r3', 'c2', 'menu'); assert m == ['Plage collée : 2 × 2.'], m
        b.copier(t2, ('r1', 'c1'), ('r1', 'c3'), 'ruban'); m = b.coller(t2, 'r4', 'c1', 'ruban'); assert m == ['Plage collée : 1 × 3.'], m
        b.copier(t2, ('r1', 'c1'), ('r1', 'c3'))
        b.slide(1)
        m = b.coller('autre-slide', 'r2', 'c1'); assert m == ['Plage collée : 1 × 3.'], m
        assert valeurs(b.etat('autre-slide'))[1] == [1, 5, 5]
        b.capture('2_autre_slide')
        b.annuler(); assert valeurs(b.etat('autre-slide'))[1] == ['dzq', 'dq', 'q']   # état d'avant le collage (copie de A)
        b.retablir(); assert valeurs(b.etat('autre-slide'))[1] == [1, 5, 5]
        b.slide(0)
        p = b.enregistrer(); b.f5(); b.capture('3_F5')
        assert valeurs(b.etat(a))[3] == [1, 5, 5]
    finally:
        b.fin()


def test_bug2_refus_legitime_explicite_et_remede(app):
    """Destination compacte, police source plus grande : refus explicite et précis, rien de modifié (projet, historique) ;
    « Valeurs uniquement » (remède indiqué) réussit. Plage qui dépasse : refus explicite, aucun agrandissement."""
    page, pid = app()
    b = Banc(page, pid, 'bug2_refus')
    try:
        a, t2 = deux_tableaux(b)
        regler(page, pid, f"const s=p.slides[0];s.elements.find(e=>e.elementId==='{a}').layout.height=0.14;s.elements.find(e=>e.elementId==='{t2}').style.fontSizePt=12;")
        b.verifier('projet préparé')
        avant = b.etat(a)
        b.copier(t2, ('r1', 'c1'), ('r1', 'c3'))
        m = b.coller(a, 'r4', 'c1')
        assert len(m) == 1 and m[0].startswith('Collage refusé') and 'ligne 4' in m[0] and 'Valeurs uniquement' in m[0], m
        assert b.etat(a) == avant, 'refus avec modification partielle'
        b.capture('refus_police')
        m = b.coller(a, 'r4', 'c1', 'Cellules : Valeurs uniquement')
        assert m == ['Valeurs collées : 1 × 3.'], m
        assert valeurs(b.etat(a))[3] == [1, 5, 5] and b.etat(a)['layout'] == avant['layout']
        avant = b.etat(a)
        b.copier(t2, ('r1', 'c1'), ('r1', 'c3'))
        m = b.coller(a, 'r3', 'c2')
        assert m and 'dépasse la destination' in m[0], m
        assert b.etat(a) == avant
    finally:
        b.fin()


# ======================================================================================== PRESSE-PAPIERS
def test_presse_papiers_campagne(app):
    """Cellule, ligne, colonne, plage avec vides, fusion, chevauchement, limites, TSV externe (Excel simulé), Ctrl+X d'une
    plage (refus historique) et d'un tableau entier, collages successifs, sélection changée, source supprimée, autre slide."""
    page, pid = app()
    b = Banc(page, pid, 'presse_papiers')
    try:
        a, t2 = deux_tableaux(b)
        b.copier(a, ('r1', 'c1'), ('r1', 'c1')); m = b.coller(t2, 'r4', 'c3'); assert m == ['Plage collée : 1 × 1.'], m
        b.copier(a, ('r2', 'c1'), ('r2', 'c3')); m = b.coller(t2, 'r2', 'c1'); assert m == ['Plage collée : 1 × 3.'], m   # ligne
        b.copier(a, ('r1', 'c2'), ('r4', 'c2')); m = b.coller(t2, 'r1', 'c3'); assert m == ['Plage collée : 4 × 1.'], m   # colonne, vides compris
        assert [r[2] for r in valeurs(b.etat(t2))] == ['z', 'dq', '', '']
        b.copier(a, ('r1', 'c1'), ('r2', 'c2')); m = b.coller(a, 'r2', 'c2'); assert m == ['Plage collée : 2 × 2.'], m   # chevauchement
        assert valeurs(b.etat(a))[1][1:] == ['d', 'z'] and valeurs(b.etat(a))[2][1:] == ['dzq', 'dq']
        m = b.coller(a, 'r4', 'c3'); assert 'dépasse' in m[0], m   # limite
        m = b.coller(a, 'r3', 'c1', cible=('r4', 'c2')); assert m == ['Plage collée : 2 × 2.'], m   # plage cible de même taille
        m = b.coller(a, 'r1', 'c1', cible=('r3', 'c3')); assert 'ambiguë' in m[0], m   # plage cible incompatible
        # fusion : source contenant une fusion (ruban Disposition), collée ailleurs
        b.plage(t2, ('r3', 'c1'), ('r3', 'c2')); b.ribbon_btn('Disposition', 'Fusionner les cellules', 'fusionner t2 r3 c1:c2')
        b.copier(t2, ('r3', 'c1'), ('r4', 'c2')); m = b.coller(a, 'r1', 'c2'); assert m == ['Plage collée : 2 × 2.'], m
        assert any(x['rowKey'] == 'r1' and x['columnKey'] == 'c2' and x['colSpan'] == 2 for x in b.etat(a)['content'].get('merges', []))
        b.td(t2, 'r3', 'c1').click(); m = b.copier(t2, ('r3', 'c1'), ('r3', 'c3'))   # plage qui coupe une fusion : copie refusée ? non, la fusion est entière
        # Ctrl+X d'une plage : refus historique, rien supprimé
        avant = b.etat(a); b.plage(a, ('r1', 'c1'), ('r1', 'c1')); b.vider(); b.raccourci('Control+x', 'couper une plage')
        assert 'Couper une plage' in b.toasts()[0] and b.etat(a) == avant
        # Ctrl+X du tableau entier puis Ctrl+V : tableau restauré à l'identique (autre identifiant possible)
        b.td(t2, 'r1', 'c1').click(modifiers=['Alt']); avant_t2 = b.etat(t2); b.raccourci('Control+x', 'couper le tableau entier')
        assert b.etat(t2) is None
        page.locator('.dm-workspace-canvas').click(position={"x": 5, "y": 5}); b.raccourci('Control+v', 'coller le tableau coupé')
        colle = page.evaluate("()=>TrameAtelier.courant().getSelection().elementId")
        assert valeurs(b.etat(colle)) == valeurs(avant_t2)
        # TSV externe (Excel simulé) : Ctrl+V crée un tableau (convention historique), collage spécial remplit des cellules
        page.evaluate("async t=>{await navigator.clipboard.write([new ClipboardItem({'text/plain':new Blob([t],{type:'text/plain'})})]);}", "Fonds\tVL\r\nPEQ\t105,25\r\n")
        m = b.coller(a, 'r3', 'c2', 'options:Valeurs uniquement'); assert m == ['Valeurs collées : 2 × 2.'], m
        assert valeurs(b.etat(a))[2][1:3] == ['Fonds', 'VL'] and valeurs(b.etat(a))[3][1:3] == ['FUND_A', 105.25]
        # source supprimée après copie, puis changement de slide avant collage
        b.copier(colle, ('r1', 'c1'), ('r1', 'c3')); source = valeurs(b.etat(colle))[0]
        b.td(colle, 'r1', 'c1').click(modifiers=['Alt']); b.raccourci('Delete', 'supprimer le tableau source')
        page.locator("[data-ref=btnAddSlide]").click(); b.verifier('nouvelle slide')
        t3 = b.inserer()
        m = b.coller(t3, 'r2', 'c1'); assert m == ['Plage collée : 1 × 3.'], m
        assert valeurs(b.etat(t3))[1] == source == [1, 5, 'z']
        m = b.coller(t3, 'r3', 'c1'); assert m == ['Plage collée : 1 × 3.'], m   # collage successif
        b.capture('fin')
        b.annuler(2); assert valeurs(b.etat(t3))[1] == ['', '', '']
        b.retablir(2); b.enregistrer(); b.f5()
    finally:
        b.fin()


# ======================================================================================== SCÉNARIO COMBINÉ RÉEL
def test_scenario_combine_workspace(app, tmp_path):
    """Plusieurs dizaines de gestes réels enchaînés (structure, police, gras, alignement, fusion, collages, Lignes/Colonnes
    égales, duplication, déplacement vers une autre slide, Undo ×6 / Redo ×6, sauvegarde, F5, reprise), invariants après
    chacun ; puis exports PPTX (tailles de police lues dans le XML) et PDF (tailles lues dans le texte), miniature."""
    page, pid = app()
    b = Banc(page, pid, 'scenario')
    try:
        a, t2 = deux_tableaux(b)
        b.k1 += [a, t2]
        b.plage(a, ('r1', 'c1'), ('r1', 'c3')); b.raccourci('Control+b', 'gras r1')
        b.taille(14, 'r1 en 14 pt')
        b.plage(a, ('r2', 'c1'), ('r4', 'c3')); b.taille(9, 'corps en 9 pt')
        b.ribbon_btn('Accueil', 'Centrer', 'centrer le corps')
        b.structure(a, 'r2', 'c2', 'Insérer une ligne en dessous')
        b.structure(a, 'r2', 'c2', 'Insérer une colonne à droite')
        e = b.etat(a); nouv = [c['columnKey'] for c in e['content']['columns'] if c['columnKey'] not in ('c1', 'c2', 'c3')][0]
        assert e['style']['cellStyles']['r1'][nouv].get('bold') is True and e['style']['cellStyles']['r1'][nouv].get('fontSizePt') == 14, 'nouvelle colonne : styles de la voisine non repris'
        b.structure(a, 'r1', 'c1', 'Insérer une ligne au-dessus')
        b.plage(a, ('r3', 'c3'), ('r4', 'c3')); b.ribbon_btn('Disposition', 'Fusionner les cellules', 'fusionner')
        b.copier(t2, ('r1', 'c1'), ('r1', 'c3')); b.coller(a, 'r4', 'c1')
        b.td(a, 'r1', 'c1').click(modifiers=['Alt']); b.ribbon_btn('Disposition', 'Lignes égales', 'lignes égales')
        b.ribbon_btn('Disposition', 'Colonnes égales', 'colonnes égales')
        b.structure(a, 'r2', 'c1', 'Supprimer la ligne', confirmer=True)
        R, C = b.cles(a)
        b.plage(a, (R[2], C[2]), (R[2], C[2])); b.ribbon_btn('Disposition', 'Annuler la fusion', 'fractionner')
        b.copier(a, (R[0], C[0]), (R[1], C[1])); b.coller(t2, 'r2', 'c2')
        b.plage(t2, ('r2', 'c2'), ('r3', 'c3')); b.ribbon_btn('Accueil', 'Aligner à droite', 'aligner à droite')
        b.ribbon_btn('Accueil', 'Aligner en bas', 'aligner en bas')
        b.td(t2, 'r1', 'c1').click(modifiers=['Alt']); b.raccourci('Control+d', 'dupliquer B')
        dup = page.evaluate("()=>TrameAtelier.courant().getSelection().elementId")
        b.raccourci('Control+x', 'couper le duplicata'); page.locator("[data-ref=btnAddSlide]").click(); b.verifier('slide 2')
        page.locator('.dm-workspace-canvas').click(position={"x": 5, "y": 5}); b.raccourci('Control+v', 'coller le duplicata sur la slide 2')
        dup2 = page.evaluate("()=>TrameAtelier.courant().getSelection().elementId")
        b.td(dup2, 'r1', 'c1').click(modifiers=['Alt']); b.taille(13, 'duplicata 13 pt')
        b.slide(0)
        b.td(a, R[0], C[0]).click(modifiers=['Alt']); b.taille(11, 'A en 11 pt')
        b.capture('1_avant_annulations')
        etat_complet = page.evaluate("()=>JSON.stringify(TrameAtelier.courant().getProject().slides)")
        b.annuler(6); b.retablir(6)
        assert page.evaluate("()=>JSON.stringify(TrameAtelier.courant().getProject().slides)") == etat_complet, 'Undo ×6 / Redo ×6 non identique'
        b.enregistrer(); b.f5(); b.capture('2_apres_F5')
        assert page.evaluate("()=>JSON.stringify(TrameAtelier.courant().getProject().slides)") == etat_complet, 'état différent après F5'
        b.structure(a, R[0], C[1], 'Insérer une colonne à gauche')
        R, C = b.cles(a)
        b.saisir(a, R[0], C[1], 'Reprise')
        b.td(a, R[0], C[1]).click(); b.taille(20, 'cellule 20 pt')
        assert b.ruban_taille() == '20'
        b.capture('3_reprise')
        p = b.enregistrer()
        # miniature : la police du tableau n'y est pas écrasée (même rapport que la slide)
        mini = page.evaluate("""()=>{const t=document.querySelector('.dm-workspace-thumbs table');if(!t)return null;const td=t.querySelector('td');
          const f=t.closest('[data-dm-slide-id]').getBoundingClientRect().width;return parseFloat(getComputedStyle(td).fontSize)/(f/960)*0.75;}""")
        assert mini is None or mini > 4, f'miniature : police {mini} pt'
        # exports réels du projet synthétique
        from config import Settings
        from trame import export_service
        (tmp_path / 'images').mkdir(parents=True, exist_ok=True)
        reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
        plan, octets, ctx = export_service.preparer(reglages, p, "modern", None)
        assert octets, [x for x in plan.avertissements if x["niveau"] == "bloquant"]
        (OUT / 'scenario.pptx').write_bytes(octets)
        xml = zipfile.ZipFile(io.BytesIO(octets)).read("ppt/slides/slide1.xml").decode("utf8", "ignore")
        tailles = sorted({int(x) for t in re.findall(r"<a:tbl>.*?</a:tbl>", xml, re.S) for x in re.findall(r'<a:rPr[^>]* sz="(\d+)"', t)})
        assert tailles and min(tailles) >= 800, f'PPTX : tailles de police des tableaux {tailles} (centièmes de pt)'
    finally:
        b.fin()


def test_pdf_reel_police_apres_insertion(app, tmp_path):
    """Export PDF réel d'un tableau après insertions de lignes/colonnes (et d'un tableau déjà corrompu) : tailles des textes
    lues dans le PDF = tailles du modèle (avant correction : 2 pt)."""
    from concurrent.futures import ThreadPoolExecutor
    from config import Settings
    from trame import export_pdf
    from pypdf import PdfReader
    page, pid = app()
    page.set_viewport_size({"width": 2560, "height": 1440})
    b = Banc(page, pid, 'pdf')
    try:
        a = b.inserer()
        b.saisir(a, 'r1', 'c1', 'Alpha'); b.saisir(a, 'r2', 'c2', 'Beta')
        b.structure(a, 'r2', 'c2', 'Insérer une ligne en dessous'); b.structure(a, 'r2', 'c2', 'Insérer une colonne à droite')
        p = b.enregistrer()
        reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=False)
        (tmp_path / "images").mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(1) as ex:
            res = ex.submit(export_pdf.generer, reglages, p, False).result(timeout=240)
        assert res.octets and res.octets[:5] == b"%PDF-" and not res.bloquant, res.avertissements
        (OUT / 'pdf_apres_insertion.pdf').write_bytes(res.octets)
        tailles = {}

        def visite(texte, cm, tm, fd, fs):
            if texte.strip() in ('Alpha', 'Beta'):
                tailles[texte.strip()] = abs(fs * (tm[3] or 1)) * (abs(cm[3]) or 1)
        PdfReader(io.BytesIO(res.octets)).pages[0].extract_text(visitor_text=visite)
        assert set(tailles) == {'Alpha', 'Beta'}, tailles
        (OUT / 'pdf_tailles.json').write_text(json.dumps(tailles), encoding='utf-8')
        assert all(v > 6 for v in tailles.values()), f'PDF : tailles {tailles}'
    finally:
        b.fin()


def test_compaction_legitime_p8_10b_conservee(app):
    """Non-régression P8-10B : un cadre réellement trop petit pour son texte réduit toujours les polices à l'affichage
    (taille d'origine conservée dans le modèle, restituée quand le cadre est agrandi)."""
    page, pid = app([{"rows": 6, "cols": 3, "layout": {"x": .1, "y": .1, "width": .5, "height": .5, "rotation": 0}}])
    regler(page, pid, "const e=p.slides[0].elements[0];e.style.fontSizePt=14;e.layout.height=0.05;")
    b = Banc(page, pid, 'compaction_legitime')
    try:
        b.verifier('cadre trop petit')
        fit = page.evaluate("()=>{const e=TrameAtelier.courant().getProject().slides[0].elements[0],T=DeckMaker.workspace.tables;return T.rowLayout(e,e.layout.height*540-T.frameBorderInsetPt(e));}")
        assert fit['k'] < 1 and fit['pad'] == 0, fit
        assert b.etat('t0')['style']['fontSizePt'] == 14
        b.capture('compacte')
        regler(page, pid, "p.slides[0].elements[0].layout.height=0.5;")
        b.verifier('cadre agrandi')
        fit = page.evaluate("()=>{const e=TrameAtelier.courant().getProject().slides[0].elements[0],T=DeckMaker.workspace.tables;return T.rowLayout(e,e.layout.height*540-T.frameBorderInsetPt(e));}")
        assert fit['k'] == 1, fit
    finally:
        b.fin()
