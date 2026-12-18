"""P10-06 D4 — réimportation de la description native (c:userShapes) écrite par TRAME, sans confondre les annotations
PowerPoint externes. Données synthétiques ; PowerPoint réel : voir le journal COM du lot (tests séparés)."""
import copy
import io
import re
import zipfile

from lxml import etree

from trame import conversion
from test_p10_01_composants_graphiques import reglages, source, par_nom, exporter

CDR = "http://schemas.openxmlformats.org/drawingml/2006/chartDrawing"
MARQUE = "trame:chart-description:v1"


def modele(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    return r, m


def reimporter(r, contenu, tmp_path, nom="retour.pptx"):
    f = tmp_path / nom
    f.write_bytes(contenu)
    m, _ = conversion.convertir(r, f, None, f.name)
    return m


def dessins(contenu):
    z = zipfile.ZipFile(io.BytesIO(contenu))
    return z, [n for n in z.namelist() if re.match(r"ppt/drawings/drawing\d+\.xml$", n)]


def reecrire(contenu, nom, fonction):
    sortie = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(contenu)) as zi, zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in zi.infolist():
            d = zi.read(i.filename)
            if i.filename == nom:
                d = fonction(d)
            zo.writestr(i, d)
    return sortie.getvalue()


STYLE = {"fontFamily": "Arial", "fontSizePt": 13, "bold": True, "italic": True, "underline": True, "color": "#1D4274",
         "highlightColor": "#FFFF00", "align": "center"}


def test_aller_retour_texte_style_position(tmp_path):
    r, m = modele(tmp_path)
    els = par_nom(m)
    for nom, pos in (("COL", "bottom"), ("LIG", "right"), ("CAM", "top")):
        els[nom]["style"].update(title="T " + nom, showTitle=True, description={"show": True, "text": "Ligne 1\nLigne 2 " + nom, "position": pos, "style": dict(STYLE)})
        els[nom]["description"] = "Accessibilité " + nom
    els["BAR"]["style"]["description"] = {"show": True, "text": "Manuelle", "style": {"fontSizePt": 10}}
    els["BAR"]["style"]["layout"] = {"description": {"x": 0.2, "y": 0.5, "w": 0.4, "h": 0.1}}
    retour = par_nom(reimporter(r, exporter(r, m), tmp_path))
    for nom, pos in (("COL", "bottom"), ("LIG", "right"), ("CAM", "top")):
        d = retour[nom]["style"]["description"]
        assert d["text"] == "Ligne 1\nLigne 2 " + nom and d["show"] is True, (nom, d)
        assert d.get("position", "top") == pos, (nom, d)
        for k, v in STYLE.items():
            assert d["style"][k] == v, (nom, k, d["style"])
        assert "layout" not in retour[nom]["style"] or "description" not in retour[nom]["style"]["layout"]
        assert "Ligne 1" not in (retour[nom].get("description") or "")          # element.description n'est pas écrasé
    b = retour["BAR"]["style"]
    assert b["description"]["text"] == "Manuelle" and "position" not in b["description"]
    assert abs(b["layout"]["description"]["x"] - 0.2) < 1e-3 and abs(b["layout"]["description"]["w"] - 0.4) < 1e-3
    # ancien graphique sans description : rien n'est ajouté
    assert "description" not in retour["AIR"]["style"]


def test_reexport_sans_duplication_et_stable(tmp_path):
    r, m = modele(tmp_path)
    par_nom(m)["COL"]["style"]["description"] = {"show": True, "text": "Stable", "position": "bottom"}
    premier = exporter(r, m)
    m2 = reimporter(r, premier, tmp_path)
    second = exporter(r, m2)
    z, noms = dessins(second)
    assert len(noms) == 1
    d = etree.fromstring(z.read(noms[0]))
    assert len(d.findall("{%s}relSizeAnchor" % CDR)) == 1 and "".join(d.itertext()).count("Stable") == 1
    m3 = reimporter(r, second, tmp_path, "retour2.pptx")
    assert par_nom(m3)["COL"]["style"]["description"] == par_nom(m2)["COL"]["style"]["description"]


def test_annotation_externe_et_ancien_export_non_confondus(tmp_path):
    r, m = modele(tmp_path)
    par_nom(m)["COL"]["style"]["description"] = {"show": True, "text": "Vraie description"}
    contenu = exporter(r, m)
    z, noms = dessins(contenu)

    def ajouter_externe(octets):
        racine = etree.fromstring(octets)
        copie = copy.deepcopy(racine[0])
        nv = copie.find(".//{%s}cNvPr" % CDR)
        nv.set("name", "Zone de texte 5")
        nv.attrib.pop("descr", None)
        copie.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}t").text = "Annotation externe"
        racine.append(copie)
        return etree.tostring(racine, xml_declaration=True, encoding="UTF-8", standalone=True)

    avec = par_nom(reimporter(r, reecrire(contenu, noms[0], ajouter_externe), tmp_path))
    assert avec["COL"]["style"]["description"]["text"] == "Vraie description"
    assert "Annotation externe" not in str(avec["COL"]["style"]) and "1 zone(s) de texte" in avec["COL"]["description"]

    def sans_marqueur(octets):
        return octets.replace(MARQUE.encode(), b"")

    ancien = par_nom(reimporter(r, reecrire(contenu, noms[0], sans_marqueur), tmp_path, "ancien.pptx"))
    assert "description" not in ancien["COL"]["style"]                                    # export d'avant le marqueur : jamais deviné
    assert "1 zone(s) de texte" in ancien["COL"]["description"]                           # …mais signalé


def test_description_masquee_et_modification_powerpoint_simulee(tmp_path):
    r, m = modele(tmp_path)
    par_nom(m)["COL"]["style"]["description"] = {"show": False, "text": "Masquée"}
    par_nom(m)["LIG"]["style"]["description"] = {"show": True, "text": "Avant"}
    contenu = exporter(r, m)
    z, noms = dessins(contenu)
    assert len(noms) == 1                                                                 # la masquée n'est pas exportée (limite documentée)
    retour = par_nom(reimporter(r, contenu, tmp_path))
    assert "description" not in retour["COL"]["style"]

    def modifier(octets):   # ce que PowerPoint écrit après édition : autre texte, souligné, alignement à droite
        t = octets.decode("utf-8").replace("Avant", "Après modif PowerPoint").replace('u="none"', 'u="sng"').replace('algn="l"', 'algn="r"')
        return t.encode("utf-8")

    apres = par_nom(reimporter(r, reecrire(contenu, noms[0], modifier), tmp_path, "modifie.pptx"))
    d = apres["LIG"]["style"]["description"]
    assert d["text"] == "Après modif PowerPoint" and d["style"]["underline"] is True and d["style"]["align"] == "right"
