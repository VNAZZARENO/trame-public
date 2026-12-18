"""P12-33, Cadre fixe : modifications MANUELLES dans le vrai Workspace. Réutilise le banc de robustesse P12-22 (gestes réels et
invariants modèle = dessin après chaque geste) ; s'y ajoute l'invariant du mode : cadre extérieur strictement identique."""
import random

import pytest
from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p12_22_robustesse_tableaux import Banc, regler, valeurs

BOUTON = ".dm-workspace-ribbon button[aria-label^='Cadre fixe']"
MIN_POLICE = """id => { const T = DeckMaker.workspace.tables, e = TrameAtelier.courant().getProject().slides.flatMap(s => s.elements).find(x => x.elementId === id),
  f = T.rowLayout(e, e.layout.height * 540 - T.frameBorderInsetPt(e)); return { k: f.k, deborde: f.overflow || f.narrow, police: T.fitSize(e.style.fontSizePt || 11, f.k) }; }"""


class BancFixe(Banc):
    """Après chaque geste : cadre du tableau suivi inchangé, contenu dans le cadre, police lisible."""
    suivi = cadre = None

    def verifier(self, geste):
        super().verifier(geste)
        if self.suivi:
            assert self.etat(self.suivi)["layout"] == self.cadre, f"cadre modifié par « {geste} »"
            m = self.page.evaluate(MIN_POLICE, self.suivi)
            assert not m["deborde"] and m["police"] >= 5, (geste, m)

    def fixer(self, eid):
        self.td(eid, "r1", "c1").click(modifiers=["Alt"])
        self.page.get_by_role("tab", name="Disposition", exact=True).click()
        self.page.locator(BOUTON).click()
        assert self.etat(eid)["fixedFrame"] is True
        self.suivre(eid)

    def hauteur(self, eid, rk, pt):
        self.td(eid, rk, self.cles(eid)[1][0]).click()
        self.page.get_by_role("tab", name="Disposition", exact=True).click()
        c = self.page.locator(".dm-workspace-row--dim").first.locator("input:not([type=range])").first
        c.fill(str(pt))
        c.press("Enter")
        self.verifier(f"hauteur de {rk} : {pt} pt")

    def suivre(self, eid):
        self.suivi, self.cadre = eid, self.etat(eid)["layout"]


@pytest.fixture
def banc(app, request):  # noqa: F811
    page, pid = app([{"rows": 5, "cols": 4, "layout": {"x": .1, "y": .1, "width": .5, "height": .35, "rotation": 0}}])
    b = BancFixe(page, pid, request.node.name)
    yield b
    b.fin()


def test_structure_saisie_undo_f5(banc):
    b = banc
    for i, k in enumerate(("r1", "r2", "r3")):
        b.saisir("t0", k, "c1", f"Ligne {i}")
    b.fixer("t0")
    e0 = b.etat("t0")
    b.structure("t0", "r2", "c2", "Insérer une ligne en dessous")
    b.structure("t0", "r2", "c2", "Insérer une ligne au-dessus")
    b.structure("t0", "r2", "c2", "Insérer une colonne à droite")
    b.structure("t0", "r2", "c2", "Insérer une colonne à gauche")
    assert [len(x) for x in b.cles("t0")] == [7, 6]
    b.capture("insertions")
    e1 = b.etat("t0")
    b.annuler(4)
    assert b.etat("t0") == e0
    b.retablir(4)
    assert b.etat("t0") == e1
    b.saisir("t0", "r3", "c3", "Un commentaire de gestion assez long pour revenir plusieurs fois à la ligne")
    b.structure("t0", "r5", "c4", "Supprimer la ligne", confirmer=True)
    b.structure("t0", "r4", "c4", "Supprimer la colonne", confirmer=True)
    b.enregistrer()
    b.f5()
    b.td("t0", "r1", "c1").click(modifiers=["Alt"])
    b.taille(16, "tableau entier")
    b.structure("t0", "r1", "c1", "Insérer une ligne en dessous")
    assert [r[0] for r in valeurs(b.etat("t0"))][0] == "Ligne 0"


def test_hauteurs_choisies_lignes_egales_et_refus(banc):
    """Hauteur d'une ligne : les autres absorbent ; hauteur impossible : refus, rien ne change."""
    b = banc
    b.saisir("t0", "r1", "c1", "Texte")
    b.fixer("t0")
    b.hauteur("t0", "r2", 60)
    h = [(b.etat("t0")["style"].get("rowStyles") or {}).get(k, {}).get("heightPt") for k in b.cles("t0")[0]]
    assert h[1] == pytest.approx(60, abs=.01), h
    avant = b.etat("t0")
    b.vider()
    b.hauteur("t0", "r2", 390)
    assert b.etat("t0") == avant and any("Cadre fixe" in t for t in b.toasts()), b.toasts()
    b.td("t0", "r1", "c1").click()
    b.ribbon_btn("Disposition", "Lignes égales", "lignes égales")


def test_collage_fusion_duplication(banc):
    b = banc
    for rk in ("r1", "r2"):
        for ck in ("c1", "c2"):
            b.saisir("t0", rk, ck, f"{rk}{ck}")
    b.fixer("t0")
    b.copier("t0", ("r1", "c1"), ("r2", "c2"))
    b.coller("t0", "r4", "c3")
    assert valeurs(b.etat("t0"))[3][2] == "r1c1"
    b.td("t0", "r3", "c2").click()
    b.raccourci("Delete", "vider r3|c2")
    b.plage("t0", ("r3", "c1"), ("r3", "c2"))
    b.ribbon_btn("Disposition", "Fusionner les cellules", "fusion")
    b.structure("t0", "r4", "c1", "Insérer une ligne en dessous")
    assert b.etat("t0")["content"]["merges"]
    b.td("t0", "r1", "c1").click(modifiers=["Alt"])
    b.raccourci("Control+d", "dupliquer")
    copies = b.page.evaluate("() => TrameAtelier.courant().getProject().slides[0].elements.map(e => [e.elementId, e.fixedFrame])")
    assert [c[1] for c in copies] == [True, True]


def test_trop_de_lignes_refus_atomique(banc):
    """Insertions répétées dans un petit cadre : refus explicite sous 5 pt, tableau intact, jamais de police illisible."""
    b = banc
    regler(b.page, b.pid, "p.slides[0].elements[0].layout.height=.12;")
    b.saisir("t0", "r1", "c1", "Texte")
    b.fixer("t0")
    b.vider()
    for i in range(30):
        avant = b.etat("t0")
        raison = b.structure("t0", "r1", "c1", "Insérer une ligne en dessous")
        if b.etat("t0") == avant:
            break
    assert i < 29 and "Cadre fixe" in " ".join([raison or "", *b.toasts()]), (raison, b.toasts())
    b.capture("refus")


def test_sequence_aleatoire(banc):
    """Recherche de rupture : 45 gestes réels tirés au sort (graine fixe), puis Annuler jusqu'au départ."""
    b, alea = banc, random.Random(1233)
    b.saisir("t0", "r1", "c1", "Départ")
    b.fixer("t0")
    e0, n = b.etat("t0"), 0
    for _ in range(45):
        avant, (lignes, cols) = b.etat("t0"), b.cles("t0")
        rk, ck, op = alea.choice(lignes), alea.choice(cols), alea.choice(["ligne", "ligne", "colonne", "suppr", "supprc", "hauteur", "texte", "egales"])
        if op == "ligne":
            b.structure("t0", rk, ck, alea.choice(["Insérer une ligne en dessous", "Insérer une ligne au-dessus"]))
        elif op == "colonne":
            b.structure("t0", rk, ck, alea.choice(["Insérer une colonne à droite", "Insérer une colonne à gauche"]))
        elif op in ("suppr", "supprc") and len(lignes) > 2 and len(cols) > 2:
            i = (lignes.index(rk), cols.index(ck))
            v = valeurs(avant)
            plein = any(x not in (None, "") for x in (v[i[0]] if op == "suppr" else [r[i[1]] for r in v]))
            b.structure("t0", rk, ck, "Supprimer la ligne" if op == "suppr" else "Supprimer la colonne", confirmer=plein)
        elif op == "hauteur":
            b.hauteur("t0", rk, alea.choice([8, 20, 45, 70]))
        elif op == "texte":
            b.saisir("t0", rk, ck, "mot " * alea.randint(1, 12))
        elif op == "egales":
            b.td("t0", rk, ck).click()
            b.ribbon_btn("Disposition", "Lignes égales", "lignes égales")
        n += b.etat("t0") != avant
    assert n >= 20, n
    b.capture("apres")
    undo = b.page.locator("[data-ref=btnUndo]")
    for _ in range(80):
        if b.etat("t0") == e0 or not undo.is_enabled():
            break
        undo.click()
    assert b.etat("t0") == e0


def test_desactive_rien_ne_change(banc):
    """Cadre fixe désactivé : insertion = croissance habituelle (comportement de la base)."""
    b = banc
    b.saisir("t0", "r1", "c1", "Texte")
    b.fixer("t0")
    b.suivi = None
    b.page.locator(BOUTON).click()
    assert "fixedFrame" not in b.etat("t0")
    h = b.etat("t0")["layout"]["height"]
    b.structure("t0", "r1", "c1", "Insérer une ligne en dessous")
    assert b.etat("t0")["layout"]["height"] > h
    expect(b.page.locator(".dm-workspace-el__fixed")).to_have_count(0)
