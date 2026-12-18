"""Phase 9 batch 01, dernière clôture — D5 (association des lignes techniques) et D6 (contrat de restoreStroke), côté
serveur. Données synthétiques, sans LibreOffice.

D5 : les duplications sont REPRODUITES PAR MODIFICATION DU XML du PPTX exporté (copie d'éléments, identifiants neufs,
marque des lignes recopiée), comme le fait PowerPoint ; la recette dans le vrai PowerPoint est dans les preuves du lot.
Scénarios : (1) zone de texte et sa ligne dupliquées DANS le même groupe (cas du contre-audit : original 8, copie 999,
marque « :8 ») ; (2) graphique et sa ligne dupliqués dans le même groupe ; (3) groupe entier dupliqué (déjà validé) ;
(4) zone tournée à bordures partielles dupliquée dans son groupe ; (5) copie superposée exactement à l'original ;
(6) ligne technique isolée (déplacée) et marque inassociable : trait natif indépendant ; (7) vrai connecteur conservé.
Deux cycles import / export : bordures contrôlées objet par objet, nombre de lignes stable, aucune image.
"""
import copy
import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR
from pptx.util import Pt

from trame import conversion, projets
from trame_api import creer_app
from test_p9_03_export_bordures import CADRES, NS, exporter, par_nom, reglages, source
from test_p9_cloture_d3_import import preuve

P = f"{{{NS['p']}}}"
EMU_PT = 12700


def xfrm(n):
    return n.find("p:spPr/a:xfrm", NS) if n.find("p:spPr/a:xfrm", NS) is not None else n.find("p:xfrm", NS)


def deplacer(n, dy):
    off = xfrm(n).find("a:off", NS)
    off.set("y", str(int(off.get("y")) + dy))


def nom(n):
    return n.find(".//p:cNvPr", NS).get("name")


def par_nom_xml(conteneur, libelle):
    return next(n for n in conteneur if n.find("*/p:cNvPr", NS) is not None and nom(n) == libelle)


def copier(arbre, conteneur, elements, dy, ids=None):
    """Copie d'éléments à la PowerPoint dans le même conteneur : identifiants neufs, marque inchangée, ajoutés à la fin."""
    prochain = max(int(n.get("id")) for n in arbre.iter(P + "cNvPr")) + 1
    for i, n in enumerate(elements):
        c = copy.deepcopy(n)
        nv = c.find(".//p:cNvPr", NS)
        nv.set("id", str(ids[i] if ids else prochain))
        prochain += 1
        deplacer(c, dy)
        conteneur.append(c)


def lignes_de(conteneur, libelle_objet):
    return [n for n in conteneur if etree.QName(n).localname == "cxnSp" and nom(n).endswith("— " + libelle_objet)]


def reecrire(z, arbre):
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in z.namelist():
            zo.writestr(n, etree.tostring(arbre, xml_declaration=True, encoding="UTF-8", standalone=True) if n == "ppt/slides/slide1.xml" else z.read(n))
    return sortie.getvalue()


def scenario(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    prs = Presentation(src)
    c = prs.slides[0].shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(500), Pt(450), Pt(650), Pt(470))
    c.name = "Trait utilisateur"   # (7) vrai connecteur, sans marque
    prs.save(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    els = par_nom(m)
    for libelle, fb in CADRES.items():
        els[libelle]["style"]["frameBorder"] = fb
    for libelle, g in (("E", "grp-p9"), ("F", "grp-p9"), ("C", "grp-g"), ("D", "grp-g")):
        els[libelle]["groupId"], els[libelle]["groupName"] = g, ("Groupe P9" if g == "grp-p9" else "Groupe G")
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    arbre = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    racine = arbre.find("p:cSld/p:spTree", NS)
    gp9 = arbre.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='Groupe P9']", namespaces=NS)[0]
    gg = arbre.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='Groupe G']", namespaces=NS)[0]
    gb = arbre.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='B (bordures)']", namespaces=NS)[0]
    e = par_nom_xml(gp9, "E")
    assert e.find(".//p:cNvPr", NS).get("id") == "8" and lignes_de(gp9, "E")[0].find(".//p:cNvPr", NS).get("descr") == "TRAME:bordure:right:8"
    double = copy.deepcopy(gp9)                                                        # (3) groupe entier dupliqué
    prochain = max(int(n.get("id")) for n in arbre.iter(P + "cNvPr")) + 1
    for i, n in enumerate(double.iter(P + "cNvPr")):
        n.set("id", str(prochain + i))
    off = double.find("p:grpSpPr/a:xfrm/a:off", NS)
    off.set("x", str(int(off.get("x")) + 360 * EMU_PT))
    racine.append(double)
    copier(arbre, gp9, [e] + lignes_de(gp9, "E"), 200 * EMU_PT, ids=[999, 1000])      # (1) cas du contre-audit
    copier(arbre, gp9, [e] + lignes_de(gp9, "E")[:1], 0)                              # (5) copie superposée
    copier(arbre, gg, [par_nom_xml(gg, "D")] + lignes_de(gg, "D"), 220 * EMU_PT)       # (2) graphique dans son groupe
    copier(arbre, gb, [par_nom_xml(gb, "B")] + lignes_de(gb, "B"), 200 * EMU_PT)       # (4) zone tournée dans son groupe
    prochain = max(int(n.get("id")) for n in arbre.iter(P + "cNvPr")) + 1
    isolee = copy.deepcopy(lignes_de(gg, "D")[0])                                      # (6) ligne déplacée : sans cadre
    isolee.find(".//p:cNvPr", NS).set("id", str(prochain + 50))
    deplacer(isolee, 300 * EMU_PT)
    gg.append(isolee)
    folle = copy.deepcopy(lignes_de(gg, "D")[0])                                       # (6) marque inassociable
    nv = folle.find(".//p:cNvPr", NS)
    nv.set("id", str(prochain + 51)); nv.set("descr", "TRAME:bordure:top:zzz"); nv.set("name", "Ligne marque inconnue")
    deplacer(folle, 330 * EMU_PT)
    racine.append(folle)
    octets = reecrire(z, arbre)
    preuve("D5_duplications_xml.pptx", octets)
    return r, octets


def test_d5_association_des_lignes_techniques_apres_duplications(tmp_path):
    r, octets = scenario(tmp_path)
    fichier = tmp_path / "duplications.pptx"
    fichier.write_bytes(octets)
    attendus = {"A": 1, "B": 2, "C": 1, "D": 2, "E": 4, "F": 2, "H": 1}   # nombre d'objets par nom après duplications
    for cycle in (1, 2):
        m, _ = conversion.convertir(r, fichier, None, fichier.name)
        liste = m["slides"][0]["elements"]
        assert not [e for e in liste if e["kind"] == "image"], cycle                       # aucune rasterisation
        for libelle, n in attendus.items():
            objets = [e for e in liste if e.get("name") == libelle]
            assert len(objets) == n, (cycle, libelle, len(objets))
            for e in objets:                                                               # chacun SA bordure
                attendu = None if libelle in ("F", "H") else CADRES[libelle]
                assert e["style"].get("frameBorder") == attendu, (cycle, libelle, e["layout"], e["style"].get("frameBorder"))
        traits = {e.get("name"): e for e in liste if e["kind"] == "shape" and e["content"].get("shapeType") in ("line", "connector")}
        assert set(traits) == {"Trait utilisateur", "Bordure haut — D", "Ligne marque inconnue"}, sorted(traits)   # (6) et (7)
        contenu = exporter(r, m)
        arbre = etree.fromstring(zipfile.ZipFile(io.BytesIO(contenu)).read("ppt/slides/slide1.xml"))
        marquees = [n for n in arbre.iter(P + "cxnSp") if (n.find(".//p:cNvPr", NS).get("descr") or "").startswith("TRAME:bordure:")]
        tous = list(arbre.iter(P + "cxnSp"))
        # B 2×2 + D 2×1 + E 4×1 = 10 lignes techniques ; + 3 traits indépendants : stables d'un cycle à l'autre
        assert (len(marquees), len(tous)) == (10, 13), (cycle, len(marquees), len(tous))
        fichier = tmp_path / f"cycle{cycle}.pptx"
        fichier.write_bytes(contenu)
    preuve("D5_apres_deux_cycles.pptx", contenu)


# -- D6 : restoreStroke, contrôle explicite (serveur) ----------------------------------------------------------------------
VALEURS_D6 = [("absente", None, True), ("#FF0000", "#FF0000", True), ("#GG0000", "#GG0000", False), ("{}", {}, False),
              ("{a}", {"a": "#FF0000"}, False), ("[]", [], False), ("[#]", ["#FF0000"], False), ("5", 5, False),
              ("True", True, False), ("null", "NULL", False), ("vide", "", False), ("#FF00", "#FF00", False)]


@pytest.mark.parametrize("cas,valeur,accepte", VALEURS_D6, ids=[v[0] for v in VALEURS_D6])
def test_d6_restore_stroke_serveur_422(tmp_path, cas, valeur, accepte):
    r = reglages(tmp_path)
    modele = {"schemaVersion": None}
    src = tmp_path / "s.pptx"
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    forme = s.shapes.add_shape(1, Pt(40), Pt(40), Pt(100), Pt(60))
    forme.name = "R"
    forme.fill.solid(); forme.fill.fore_color.rgb = RGBColor(0xDC, 0xE6, 0xF5)   # forme pleine explicite
    forme.line.color.rgb = RGBColor(0x24, 0x52, 0x8F); forme.line.width = Pt(1)
    t = s.shapes.add_textbox(Pt(200), Pt(40), Pt(100), Pt(60))
    t.name, t.text_frame.text = "T", "texte"
    prs.save(src)
    modele, _ = conversion.convertir(r, src, None, src.name)
    pid = projets.creer(r, modele, "D6")["projectId"]
    client = TestClient(creer_app(r))
    avant = client.get(f"/api/projets/{pid}").json()
    p = copy.deepcopy(avant)
    els = {e["name"]: e for e in p["slides"][0]["elements"]}
    assert els["R"]["kind"] == "shape" and els["R"]["content"]["shapeType"] == "rect"
    els["R"]["style"]["stroke"] = None                      # invariant : mémoire = contour désactivé
    if cas != "absente":
        els["R"]["style"]["restoreStroke"] = None if valeur == "NULL" else valeur
    rep = client.put(f"/api/projets/{pid}", json={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert (rep.status_code == 200) == accepte and rep.status_code in (200, 422), (cas, rep.status_code, rep.text[:300])
    if not accepte:
        assert client.get(f"/api/projets/{pid}").json() == avant          # projet inchangé après le refus


@pytest.mark.parametrize("cas", ["texte", "contour_actif", "ligne"])
def test_d6_restore_stroke_objet_incompatible_ou_contour_actif_422(tmp_path, cas):
    r = reglages(tmp_path)
    src = tmp_path / "s.pptx"
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    forme = s.shapes.add_shape(1, Pt(40), Pt(40), Pt(100), Pt(60))
    forme.name = "R"
    forme.fill.solid(); forme.fill.fore_color.rgb = RGBColor(0xDC, 0xE6, 0xF5)   # forme pleine explicite
    forme.line.color.rgb = RGBColor(0x24, 0x52, 0x8F); forme.line.width = Pt(1)
    t = s.shapes.add_textbox(Pt(200), Pt(40), Pt(100), Pt(60))
    t.name, t.text_frame.text = "T", "texte"
    ligne = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(40), Pt(200), Pt(300), Pt(200))
    ligne.name = "L"
    prs.save(src)
    modele, _ = conversion.convertir(r, src, None, src.name)
    pid = projets.creer(r, modele, "D6")["projectId"]
    client = TestClient(creer_app(r))
    avant = client.get(f"/api/projets/{pid}").json()
    p = copy.deepcopy(avant)
    els = {e["name"]: e for e in p["slides"][0]["elements"]}
    cible = {"texte": "T", "contour_actif": "R", "ligne": "L"}[cas]
    assert cible in els and els["R"]["kind"] == "shape", sorted(els)
    els[cible]["style"]["restoreStroke"] = "#FF0000"           # contour_actif : R garde son contour → incohérent
    rep = client.put(f"/api/projets/{pid}", json={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert rep.status_code == 422, (cas, rep.status_code, rep.text[:300])
    assert client.get(f"/api/projets/{pid}").json() == avant
