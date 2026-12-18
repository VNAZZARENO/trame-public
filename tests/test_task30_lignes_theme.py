"""Phase 3, TASK 30 (complément) — lignes et connecteurs PowerPoint : couleur, épaisseur, tirets et absence de contour.

Convertisseur réel (`conversion.convertir`, sans rendu LibreOffice), PPTX synthétiques sur un dossier temporaire.
Thème par défaut de python-pptx : accent1 = #4F81BD ; lnStyleLst = [9 525 EMU modulé, 25 400 EMU phClr, 38 100 EMU
phClr], tous en trait plein. Les connecteurs python-pptx portent p:style (lnRef idx 2, accent1), comme PowerPoint.
1. Styles : explicites, hérités du thème (couleur de la référence, épaisseur et tirets du style), a:noFill et lnRef 0
   invisibles mais conservés, dégradé approché et signalé ; aucune couleur par défaut sans description.
2. Intégrité : lignes et connecteurs modifiables (enregistrement d'un style changé), attaches et géométrie identiques
   à l'ancien calcul, autres objets (formes, texte, tableau, graphique) strictement inchangés.
"""
import copy
import re

from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.dml import MSO_FILL, MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Emu, Pt

from test_formes_t05_22_serveur import _importer
from test_trame import reglages  # noqa: F401 — dossier de données temporaire
from trame import conversion, projets

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
ACCENT1, ACCENT2 = "#4F81BD", "#C0504D"   # thème par défaut de python-pptx (vérifié dans le test)


def ligne(d, nom, y, **o):
    c = d.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(400000), Emu(y), Emu(4400000), Emu(y))
    c.name = nom
    if "rgb" in o:
        c.line.color.rgb = o["rgb"]
    if "w" in o:
        c.line.width = o["w"]
    if "dash" in o:
        c.line.dash_style = o["dash"]
    if o.get("aucun"):
        c.line.fill.background()
    if o.get("degrade"):
        c.line.fill.gradient()
    if "ref" in o:                                                            # lnRef : (idx, couleur du schéma)
        ref = c._element.find(f"{P}style/{A}lnRef")
        ref.set("idx", o["ref"][0])
        ref.find(f"{A}schemeClr").set("val", o["ref"][1])
    return c


def theme_avec_pointilles(d):
    """3e style de trait du thème en pointillés (sysDot) : un trait qui y renvoie hérite de ses tirets."""
    partie = d.part.slide_layout.slide_master.part.part_related_by(RT.THEME)
    xml = partie.blob.decode("utf-8")
    debut = xml.index("<a:lnStyleLst>")
    lst = xml[debut:xml.index("</a:lnStyleLst>")]
    morceaux = lst.split("</a:ln>")
    morceaux[2] = morceaux[2].replace('<a:prstDash val="solid"/>', '<a:prstDash val="sysDot"/>')
    partie._blob = (xml[:debut] + "</a:ln>".join(morceaux) + xml[debut + len(lst):]).encode("utf-8")
    assert re.search(r'<a:accent1>\s*<a:srgbClr val="4F81BD"', xml) and re.search(r'<a:accent2>\s*<a:srgbClr val="C0504D"', xml)


def par_nom(els):
    return {e["name"]: e for e in els}


# 1. Couleurs, épaisseurs, tirets, absence de contour : comparés au style source ------------------------------------
def test_styles_des_lignes_et_connecteurs(reglages, tmp_path):  # noqa: F811
    def construire(d):
        theme_avec_pointilles(d)
        ligne(d, "Rouge explicite 3 pt", 300000, rgb=RGBColor(0xC0, 0, 0), w=Pt(3))
        ligne(d, "Rouge explicite sans épaisseur", 700000, rgb=RGBColor(0xC0, 0, 0))
        ligne(d, "Thème", 1100000)
        ligne(d, "Thème tirets explicites", 1500000, dash=MSO_LINE_DASH_STYLE.DASH)
        ligne(d, "Thème accent2 style 3", 1900000, ref=("3", "accent2"))
        ligne(d, "Aucun contour", 2300000, aucun=True)
        ligne(d, "lnRef 0", 2700000, ref=("0", "accent1"))
        ligne(d, "Dégradé explicite", 3100000, degrade=True)
        k = d.shapes.add_connector(MSO_CONNECTOR.CURVE, Emu(6000000), Emu(500000), Emu(9000000), Emu(3000000))
        k.name = "Connecteur courbe du thème"
    _, _, els = _importer(reglages, tmp_path, construire)
    n = par_nom(els)
    attendu = {   # (stroke, strokeWidthPt, strokeDash, strokeOpacity)
        "Rouge explicite 3 pt": ("#C00000", 3.0, None, None),
        "Rouge explicite sans épaisseur": ("#C00000", 2.0, None, None),      # épaisseur du style du thème (lnRef 2)
        "Thème": (ACCENT1, 2.0, None, None),
        "Thème tirets explicites": (ACCENT1, 2.0, "dashed", None),
        "Thème accent2 style 3": (ACCENT2, 3.0, "dotted", None),             # couleur de la référence, style 3 du thème
        "Aucun contour": (None, None, None, 0),
        "lnRef 0": (None, None, None, 0),
        "Connecteur courbe du thème": (ACCENT1, 2.0, None, None),
    }
    for nom, (couleur, epaisseur, tiret, opacite) in attendu.items():
        st = n[nom]["style"]
        if couleur:
            assert st["stroke"] == couleur, nom
        if epaisseur:
            assert st["strokeWidthPt"] == epaisseur, nom
        assert st.get("strokeDash") == tiret and st.get("strokeOpacity") == opacite, (nom, st)
        if opacite == 0:
            assert "Trait absent dans PowerPoint" in n[nom]["description"], nom   # invisible, conservé, expliqué
        else:
            assert n[nom]["description"] is None, nom                         # rien d'approché : rien à signaler
    assert n["Connecteur courbe du thème"]["content"]["connector"]["route"] == "curved"
    assert {n[k]["content"]["shapeType"] for k in attendu if k != "Connecteur courbe du thème"} == {"line"}
    # dégradé : approché par sa première couleur (règle de Theme.remplissage) et SIGNALÉ ; jamais dk1 en silence
    deg = n["Dégradé explicite"]
    assert re.fullmatch(r"#[0-9A-F]{6}", deg["style"]["stroke"]) and "dégradé" in deg["description"]
    for e in els:                                                             # aucune couleur par défaut non signalée
        if e["content"].get("shapeType") in ("line", "connector") and e["style"]["stroke"] == "#000000":
            assert e["description"], e["name"]


def ancien_style_trait(self, forme, theme):
    """Calcul d'avant le correctif (cf6a999) : a:solidFill explicite seul, sinon dk1 ; épaisseur de a:ln seule."""
    try:
        couleur = theme.couleur(forme.line.color) if forme.line.fill.type == MSO_FILL.SOLID else None
    except Exception:
        couleur = None
    ln = forme._element.find(f"{P}spPr/{A}ln")
    w = ln.get("w") if ln is not None else None
    return {"couleur": couleur or theme.couleurs.get("dk1", "#101828"), "epaisseur": self.cadre.pt(int(w)) if (w or "").isdigit() else None,
            "tirets": None, "invisible": False, "note": None}


def normaliser(els):
    """Éléments sans identifiants aléatoires (éléments et liaisons, remplacés par leur rang), pour comparer deux conversions."""
    rang = {e["elementId"]: f"#{i}" for i, e in enumerate(els)}
    liaisons = [b["bindingId"] for e in els for b in e.get("bindings", [])]
    rang.update({ident: f"#b{i}" for i, ident in enumerate(liaisons)})
    texte = repr(els)
    for ident, r in sorted(rang.items(), key=lambda x: -len(x[0])):
        texte = texte.replace(repr(ident), repr(r))
    return eval(texte)  # noqa: S307 — repr de nos propres dictionnaires


# 2. Modifiables, attaches et géométrie conservées, autres objets strictement inchangés --------------------------------
def test_integrite_attaches_geometrie_et_autres_objets(reglages, tmp_path, monkeypatch):  # noqa: F811
    def construire(d):
        a = d.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(500000), Emu(500000), Emu(2000000), Emu(1000000))
        b = d.shapes.add_shape(MSO_SHAPE.OVAL, Emu(7000000), Emu(3500000), Emu(2000000), Emu(1000000))
        for f, nom in ((a, "A"), (b, "B")):
            f.name = nom
            f.fill.solid()
            f.fill.fore_color.rgb = RGBColor(0x24, 0x52, 0x8F)
        k = d.shapes.add_connector(MSO_CONNECTOR.ELBOW, 0, 0, 0, 0)
        k.name = "Coude du thème relié"
        k.begin_connect(a, 3)
        k.end_connect(b, 1)
        k2 = d.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
        k2.name = "Droit vert relié"
        k2.begin_connect(a, 2)
        k2.end_connect(b, 0)
        k2.line.color.rgb = RGBColor(0, 0x80, 0)
        k2.line.width = Pt(1.5)
        ligne(d, "Ligne du thème", 6200000)
        z = d.shapes.add_textbox(Emu(3500000), Emu(300000), Emu(3000000), Emu(600000))
        z.name = "Texte"
        z.text_frame.text = "Commentaire"
        t = d.shapes.add_table(2, 2, Emu(400000), Emu(4500000), Emu(3000000), Emu(1200000)).table
        t.cell(0, 0).text, t.cell(1, 1).text = "Fonds", "1,5 %"
        donnees = CategoryChartData()
        donnees.categories = ["2025", "2026"]
        donnees.add_series("Fonds", (1.0, 2.0))
        d.shapes.add_chart(XL_CHART_TYPE.LINE, Emu(8000000), Emu(300000), Emu(3500000), Emu(2500000), donnees)
    (tmp_path / "apres").mkdir()
    (tmp_path / "avant").mkdir()
    p, _, els = _importer(reglages, tmp_path / "apres", construire)
    monkeypatch.setattr(conversion.Convertisseur, "_style_trait", ancien_style_trait)
    _, _, avant = _importer(reglages, tmp_path / "avant", construire)
    monkeypatch.undo()
    apres_n, avant_n = normaliser(els), normaliser(avant)
    assert [e["name"] for e in apres_n] == [e["name"] for e in avant_n]       # aucun objet perdu ni ajouté
    traits = ("line", "connector")
    for x, y in zip(apres_n, avant_n):
        if x["content"].get("shapeType") in traits:                           # seuls style et description changent
            assert {k: v for k, v in x.items() if k not in ("style", "description")} == \
                   {k: v for k, v in y.items() if k not in ("style", "description")}, x["name"]
        else:
            assert x == y, x["name"]                                          # formes, texte, tableau, graphique
    n = par_nom(els)
    ids = {e["name"]: e["elementId"] for e in els}
    k = n["Coude du thème relié"]["content"]["connector"]
    assert (k["start"]["elementId"], k["end"]["elementId"]) == (ids["A"], ids["B"]) and n["Coude du thème relié"]["style"]["stroke"] == ACCENT1
    k = n["Droit vert relié"]["content"]["connector"]
    assert (k["start"]["elementId"], k["end"]["elementId"]) == (ids["A"], ids["B"])
    assert (n["Droit vert relié"]["style"]["stroke"], n["Droit vert relié"]["style"]["strokeWidthPt"]) == ("#008000", 1.5)
    assert len({e["elementId"] for e in els}) == len(els)
    # modifiables : le projet importé s'enregistre, puis un style de trait changé (couleur, opacité, tirets) est accepté
    cree = projets.creer(reglages, copy.deepcopy(p), "Test")
    for e in cree["slides"][0]["elements"]:
        if e["content"].get("shapeType") in traits:
            e["style"].update(stroke="#1D4274", strokeOpacity=1, strokeDash="dotted")
    enregistre = projets.enregistrer(reglages, cree["projectId"], cree, "Test", 0)
    modifies = [e for e in enregistre["slides"][0]["elements"] if e["content"].get("shapeType") in traits]
    assert len(modifies) == 3 and all(e["style"]["stroke"] == "#1D4274" and e["style"]["strokeDash"] == "dotted" for e in modifies)
    relu = projets.lire(reglages, cree["projectId"])
    k = next(e for e in relu["slides"][0]["elements"] if e["name"] == "Coude du thème relié")["content"]["connector"]
    noms = {e["elementId"]: e["name"] for e in relu["slides"][0]["elements"]}
    assert (noms[k["start"]["elementId"]], noms[k["end"]["elementId"]]) == ("A", "B")   # liaisons conservées
