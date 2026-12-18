"""Phase 9 batch 01, clôture — D3 : import / export des bordures de cadre (données synthétiques, sans LibreOffice).

D3-A : une zone de texte VIDE portant une bordure (complète ou partielle) revient à l'import comme zone de texte, mêmes
dimensions, position et bordures (jamais une forme générique, jamais perdue).
D3-B : duplication dans PowerPoint d'un objet à bordures partielles (groupe technique d'une zone de texte, d'un graphique,
groupe TRAME existant) : la copie reçoit de nouveaux identifiants, ses lignes gardent la marque de l'original. Elles
doivent rester associées à LEUR objet ; aucune ligne multipliée, aucune bordure perdue, aucun vrai connecteur supprimé,
aucune image. La duplication est reproduite ici comme PowerPoint la fait (groupe recopié, identifiants renumérotés,
copie décalée) ; la recette dans le vrai PowerPoint est dans les preuves du lot.
"""
import copy
import io
import os
import zipfile
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.util import Pt

from trame import conversion
from test_p9_03_export_bordures import CADRES, NS, TOUS, cotes, exporter, par_nom, reglages, source

VIDES = {"V4": {"enabled": True, "sides": TOUS, "widthPt": 1.5, "dash": "solid", "color": "#C00000"},
         "VP": {"enabled": True, "sides": cotes("left", "bottom"), "widthPt": 2, "dash": "dashed", "color": "#12B76A"}}


def preuve(nom, octets):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        (Path(dossier) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(dossier) / "pptx" / nom).write_bytes(octets)


def test_d3a_zone_de_texte_vide_bordee_reimportee(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    for nom, x in (("V4", 40), ("VP", 300)):
        t = s.shapes.add_textbox(Pt(x), Pt(60), Pt(200), Pt(80))
        t.name, t.text_frame.text = nom, "x"
    prs.save(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    for nom, fb in VIDES.items():
        els[nom]["content"] = {"text": "", "paragraphs": [{"runs": [{"text": "", "style": {}}], "level": 0, "list": None}]}
        els[nom]["style"]["frameBorder"] = fb
    contenu = exporter(r, m)
    preuve("D3-A_zones_vides_bordees.pptx", contenu)
    out = tmp_path / "export.pptx"
    out.write_bytes(contenu)
    m2, _ = conversion.convertir(r, out, None, out.name)
    re_els = par_nom(m2)
    for nom, fb in VIDES.items():
        assert nom in re_els, f"{nom} : zone de texte vide bordée perdue à l'import"
        e, e0 = re_els[nom], els[nom]
        assert e["kind"] == "text" and e["style"]["frameBorder"] == fb, (nom, e["kind"], e["style"].get("frameBorder"))
        assert all(abs(e["layout"][k] - e0["layout"][k]) < 1e-3 for k in ("x", "y", "width", "height")), nom
        assert e["content"]["text"] == ""
    assert len(m2["slides"][0]["elements"]) == 2
    assert not [n for n in re_els if n and n.startswith("Bordure")]


def renumeroter(arbre, element, decalage):
    """Copie à la PowerPoint : identifiants neufs (uniques dans la diapositive), position décalée, marque inchangée."""
    ids = [int(n.get("id")) for n in arbre.iter(f"{{{NS['p']}}}cNvPr")]
    prochain = max(ids) + 1
    for n in element.iter(f"{{{NS['p']}}}cNvPr"):
        n.set("id", str(prochain))
        prochain += 1
    off = element.find("p:grpSpPr/a:xfrm/a:off", NS)
    off.set("y", str(int(off.get("y")) + decalage))


def test_d3b_duplication_powerpoint_lignes_restent_a_leur_objet(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    prs = Presentation(src)   # un vrai connecteur de l'utilisateur, hors de tout groupe : il doit rester un trait
    c = prs.slides[0].shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(500), Pt(450), Pt(650), Pt(470))
    c.name = "Trait utilisateur"
    prs.save(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    for nom, fb in CADRES.items():
        els[nom]["style"]["frameBorder"] = fb
    els["E"]["groupName"] = els["F"]["groupName"] = "Groupe P9"
    els["E"]["groupId"] = els["F"]["groupId"] = "grp-p9"
    exporte = exporter(r, m)
    # Duplication des trois groupes (texte B, graphique D, groupe TRAME E + F), comme Ctrl+D dans PowerPoint
    z = zipfile.ZipFile(io.BytesIO(exporte))
    arbre = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    racine = arbre.find("p:cSld/p:spTree", NS)
    for nom in ("B (bordures)", "D (bordures)", "Groupe P9"):
        g = arbre.xpath(f"//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='{nom}']", namespaces=NS)[0]
        double = copy.deepcopy(g)
        renumeroter(arbre, double, 12700 * 200)   # copie 200 pt plus bas
        racine.append(double)
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in z.namelist():
            zo.writestr(n, etree.tostring(arbre, xml_declaration=True, encoding="UTF-8", standalone=True) if n == "ppt/slides/slide1.xml" else z.read(n))
    preuve("D3-B_duplication_simulee.pptx", sortie.getvalue())
    duplique = tmp_path / "duplique.pptx"
    duplique.write_bytes(sortie.getvalue())

    for cycle in (1, 2):
        m2, _ = conversion.convertir(r, duplique, None, duplique.name)
        liste = m2["slides"][0]["elements"]
        assert not [e for e in liste if e["kind"] == "image"]                                    # aucune image
        assert not [e for e in liste if (e.get("name") or "").startswith("Bordure")]             # lignes techniques absorbées
        traits = [e for e in liste if e.get("name") == "Trait utilisateur"]
        assert len(traits) == 1 and traits[0]["kind"] == "shape", cycle                          # vrai connecteur conservé
        for nom in ("B", "D", "E", "F"):
            paire = sorted((e for e in liste if e.get("name") == nom), key=lambda e: e["layout"]["y"])
            assert len(paire) == 2, (cycle, nom, len(paire))                                    # original + copie
            attendu = CADRES.get(nom)
            for e in paire:                                                                      # chacun SA bordure
                assert e["style"].get("frameBorder") == attendu, (cycle, nom, e["layout"]["y"], e["style"].get("frameBorder"))
        contenu = exporter(r, m2)
        lignes = etree.fromstring(zipfile.ZipFile(io.BytesIO(contenu)).read("ppt/slides/slide1.xml")).findall(".//p:cxnSp", NS)
        marquees = [l for l in lignes if (l.find(".//p:cNvPr", NS).get("descr") or "").startswith("TRAME:bordure:")]
        assert len(marquees) == 8 and len(lignes) == 9, (cycle, len(marquees), len(lignes))     # 2 × (B 2 + D 1 + E 1) + trait
        duplique.write_bytes(contenu)
    preuve("D3-B_apres_reimport_et_reexport.pptx", contenu)
