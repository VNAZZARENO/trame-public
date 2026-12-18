"""P6-24 (E4) — conservation du PowerPoint d'origine : projet obtenu par la VRAIE conversion d'import TRAME d'un
.pptx synthétique (masque avec logo, disposition « Title Only ») ; l'export garde thème, masque et dispositions,
n'écrit pas le décor en double, et masque les graphismes du masque seulement là où TRAME a changé le décor."""
from __future__ import annotations

import copy
import io
import json
import zipfile

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Pt

from trame import conversion, projets

DEPOT = "abcdef012345"


def source_pptx() -> bytes:
    prs = Presentation()
    disp = next(l for l in prs.slide_layouts if l.name == "Title Only")
    for titre in ("Synthèse fictive", "Détail fictif"):
        s = prs.slides.add_slide(disp)
        s.shapes.title.text = titre
        tb = s.shapes.add_textbox(Pt(60), Pt(200), Pt(400), Pt(60))
        tb.text_frame.text = "Contenu de la slide (synthétique)"
    # logo du MASQUE : une forme posée dans l'arbre du masque (décor commun à toutes les slides)
    brouillon = prs.slides.add_slide(prs.slide_layouts[6])
    logo = brouillon.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(600), Pt(20), Pt(90), Pt(40))
    logo.name = "Logo maître"
    prs.slide_master.shapes._spTree.append(logo._element)
    sld = prs.slides._sldIdLst[-1]
    prs.part.drop_rel(sld.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"))
    prs.slides._sldIdLst.remove(sld)
    b = io.BytesIO()
    prs.save(b)
    return b.getvalue()


def projet_importe(reglages, octets: bytes) -> dict:
    dossier = reglages.depots / DEPOT
    dossier.mkdir(parents=True)
    (dossier / "source.pptx").write_bytes(octets)
    (dossier / "manifeste.json").write_text(json.dumps({"id": DEPOT, "fichier": "origine.pptx", "statut": "pret"}), encoding="utf-8")
    projet, _ = conversion.convertir(reglages, dossier / "source.pptx", None, "origine.pptx")
    projet["trame"] = {"depot_id": DEPOT}
    return projet


def exporter(client, p, **corps):
    return client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], **corps})


def test_conservation_theme_masque_dispositions_sans_doublon(client, reglages):
    octets = source_pptx()
    p = projets.creer(reglages, projet_importe(reglages, octets), "Test")
    assert p["sourceKind"] == "import" and p["layouts"] and any(e.get("decor") for e in p["slides"][0]["elements"])
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]}).json()
    assert rap["mode"] == "conservation" and rap["exportable"] and rap["objets"]["decorParMasque"] == 2 and not rap["confirmationsRequises"]
    rep = exporter(client, p)
    assert rep.status_code == 200 and rep.headers["x-trame-export-mode"] == "conservation"
    sortie = Presentation(io.BytesIO(rep.content))
    assert len(sortie.slides) == 2
    for s, titre in zip(sortie.slides, ("Synthèse fictive", "Détail fictif")):
        assert s.slide_layout.name == "Title Only"                       # disposition d'origine
        noms = [sh.name for sh in s.shapes]
        assert not [n for n in noms if n.startswith("Masque")]           # décor dessiné par le masque, pas en double
        assert any(sh.has_text_frame and sh.text_frame.text == titre for sh in s.shapes)
        assert s._element.get("showMasterSp") is None
        assert not list(s.placeholders)                                  # espaces réservés vides retirés
    assert any(sh.name == "Logo maître" for sh in sortie.slide_master.shapes)   # masque conservé
    zs, zo = zipfile.ZipFile(io.BytesIO(octets)), zipfile.ZipFile(io.BytesIO(rep.content))
    themes = [n for n in zs.namelist() if n.startswith("ppt/theme/")]
    assert themes and all(zo.read(n) == zs.read(n) for n in themes)       # thème identique, octet pour octet
    assert len([n for n in zo.namelist() if n.startswith("ppt/slideLayouts/slideLayout")]) == \
        len([n for n in zs.namelist() if n.startswith("ppt/slideLayouts/slideLayout")])


def test_decor_modifie_dans_trame_ecrit_sur_la_slide(client, reglages):
    projet = projet_importe(reglages, source_pptx())
    s2 = projet["slides"][1]
    s2["elements"] = [e for e in s2["elements"] if not e.get("decor")]   # l'utilisateur a retiré le logo de la slide 2
    p = projets.creer(reglages, projet, "Test")
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]}).json()
    assert any(a["code"] == "decor-explicite" and a["slideId"] == s2["slideId"] for a in rap["avertissements"])
    sortie = Presentation(io.BytesIO(exporter(client, p).content))
    a, b = list(sortie.slides)
    assert a._element.get("showMasterSp") is None and b._element.get("showMasterSp") == "0"   # logo masqué sur la slide 2 seulement
