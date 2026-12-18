"""P8-10 — clôture, D4 (décision du 12/11/2026) : import PowerPoint jusqu'à 2 pt. Données synthétiques.

Création, modification, export ET import : minimum 2 pt. Cycle TRAME → PPTX → TRAME à 2, 2,5 et 3 pt (tableau, zone de
texte, forme avec texte) ; tailles lues directement dans le XML ; tableau natif, jamais une image ; valeur sous 2 pt
ramenée à 2 pt (contrainte du modèle) ; tableau compacté : le PPTX contient la taille EFFECTIVE, réimportée telle quelle
(la taille de référence interne n'est pas dans le fichier et n'est pas inventée). Aucune métadonnée ajoutée.
"""
import copy
import io

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Pt

from config import Settings
from trame import conversion, export_tableaux, projets
from trame_api import creer_app


def source(path, taille):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    t = s.shapes.add_table(2, 2, Pt(20), Pt(20), Pt(300), Pt(60)).table
    for i in range(2):
        for j in range(2):
            t.cell(i, j).text = f"L{i}C{j}" if j == 0 else str(10 * i + j + 0.5)
    zone = s.shapes.add_textbox(Pt(20), Pt(200), Pt(300), Pt(40))
    zone.text_frame.text = "Commentaire de gestion"
    forme = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(400), Pt(200), Pt(200), Pt(80))
    forme.text_frame.text = "Forme"
    for sh in (zone, forme):
        for p in sh.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(taille)
    for c in t.iter_cells():
        for p in c.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(taille)
    prs.save(path)


def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    return r


def importer(r, path):
    modele, _ = conversion.convertir(r, path, None, path.name)
    return modele


def elements(modele):
    return modele["slides"][0]["elements"]


def tailles_modele(modele):
    """(taille du tableau, tailles des zones de texte) d'un projet TRAME."""
    t = next(e for e in elements(modele) if e["kind"] == "table")
    return t["style"]["fontSizePt"], sorted(e["style"]["fontSizePt"] for e in elements(modele) if e["kind"] == "text")


def exporter(r, modele):
    p = projets.lire(r, projets.creer(r, modele, "P8-10 D4 synthetique")["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    return rep.content


def xml_tailles(contenu):
    """Tailles (sz, centièmes de pt) écrites dans le XML : tableau, autres formes ; tableau natif sans image."""
    slide = Presentation(io.BytesIO(contenu)).slides[0]
    tab = [sh for sh in slide.shapes if sh.has_table]
    assert len(tab) == 1 and not list(slide.shapes._spTree.iter(qn("p:pic")))           # tableau natif, aucune image
    autres = [sh for sh in slide.shapes if not sh.has_table]
    sz = lambda sh: {int(x.get("sz")) for x in sh._element.iter(qn("a:rPr")) if x.get("sz")}  # noqa: E731
    return sz(tab[0]), set().union(*[sz(sh) for sh in autres]) if autres else set()


@pytest.mark.parametrize("taille", [2, 2.5, 3])
def test_p8_10_d4_import_direct_2_25_3_pt(tmp_path, taille):
    src = tmp_path / "source.pptx"
    source(src, taille)
    t, textes = tailles_modele(importer(reglages(tmp_path), src))
    assert t == taille and textes and set(textes) == {taille}, (t, textes)                # avant P8-10 D4 : 4 pt


def test_p8_10_d4_sous_2_pt_ramene_a_2(tmp_path):
    # P11-16 : le plancher du contrat passe à 1 pt (1 à 4 000 pt) ; 1,5 pt et 1 pt sont conservés
    src = tmp_path / "source.pptx"
    source(src, 1.5)
    t, textes = tailles_modele(importer(reglages(tmp_path), src))
    assert t == 1.5 and set(textes) == {1.5}
    source(src, 1)                                                                         # 1 pt : minimum de PowerPoint (sz = 100)
    t, textes = tailles_modele(importer(reglages(tmp_path), src))
    assert t == 1 and set(textes) == {1}


@pytest.mark.parametrize("taille", [2, 2.5, 3])
def test_p8_10_d4_cycle_trame_pptx_trame(tmp_path, taille):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src, 11)
    modele = importer(r, src)
    for e in elements(modele):                                                             # modification dans TRAME
        if e["kind"] in ("table", "text"):
            e["style"]["fontSizePt"] = taille
    contenu = exporter(r, copy.deepcopy(modele))
    tab, autres = xml_tailles(contenu)
    assert tab == {int(taille * 100)} and autres == {int(taille * 100)}, (tab, autres)    # XML : taille exacte
    (tmp_path / "export.pptx").write_bytes(contenu)
    retour = importer(r, tmp_path / "export.pptx")
    t, textes = tailles_modele(retour)
    assert t == taille and set(textes) == {taille}, (t, textes)
    # autres propriétés préservées : textes, valeurs, police, positions des tableaux
    avant = next(e for e in elements(modele) if e["kind"] == "table")
    apres = next(e for e in elements(retour) if e["kind"] == "table")
    # texte des valeurs : la 1re importation lit « 1.5 » (1re ligne) comme texte, la réimportation comme nombre — écart
    # PRÉEXISTANT, identique à 11 pt sans aucune modification de police (hors périmètre P8-10, signalé au rapport)
    valeurs = lambda e: [[str(c.get("value")) for c in rr["cells"].values()] for rr in e["content"]["rows"]]  # noqa: E731
    assert valeurs(apres) == valeurs(avant) and apres["style"]["fontFamily"] == avant["style"]["fontFamily"]
    assert sorted(e["content"]["text"] for e in elements(retour) if e["kind"] == "text") == \
        sorted(e["content"]["text"] for e in elements(modele) if e["kind"] == "text")
    assert all(abs(apres["layout"][k] - avant["layout"][k]) < 0.002 for k in ("x", "y", "width"))


def test_p8_10_d4_tableau_compacte_taille_effective_exportee_puis_reimportee(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src, 11)
    modele = importer(r, src)
    t = next(e for e in elements(modele) if e["kind"] == "table")
    t["style"]["fontSizePt"] = 16
    t["style"].pop("rowStyles", None)                                                   # hauteurs importées (30 pt) : lignes libres
    t["layout"]["height"] = round(30 / 540, 4)                                            # 30 pt pour 2 lignes de 16 pt
    larg = [w / 12700 for w in export_tableaux.largeurs(t, int(t["layout"]["width"] * 960 * 12700))]
    b, n = export_tableaux.bordures(t), len(t["content"]["rows"])   # cadre de ecrire_tableau : demi-traits haut et bas retirés
    haut = max([v["b"]["top"]["trait"]["w"] for (i, _), v in b.items() if i == 0 and v["b"]["top"]["trait"]] + [0])
    bas = max([v["b"]["bottom"]["trait"]["w"] for (i, _), v in b.items() if i + v["pos"][2] == n and v["b"]["bottom"]["trait"]] + [0])
    aj = export_tableaux.ajustement(t, t["layout"]["height"] * 540 - (haut + bas) / 2, larg)
    k = aj["k"]
    assert 0.01 < k < 1 and not aj["deborde"], aj                                       # réellement compacté, sans débordement
    effective = export_tableaux.taille_ajustee(16, k)
    contenu = exporter(r, copy.deepcopy(modele))
    tab, _ = xml_tailles(contenu)                                                          # tableau natif, sans image
    assert tab == {int(round(effective * 100))}, (tab, effective)                                # taille effective exacte
    (tmp_path / "export.pptx").write_bytes(contenu)
    retour = next(e for e in elements(importer(r, tmp_path / "export.pptx")) if e["kind"] == "table")
    assert retour["style"]["fontSizePt"] == next(iter(tab)) / 100 != 16                      # effective, pas la référence
