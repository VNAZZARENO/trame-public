"""Cas du contrat des thèmes graphiques (P10-15), partagés par le test Python et le test de parité navigateur : données pures, aucun import de test."""
import copy

from trame import themes

STYLE = {"palette": ["#112233", "#445566", "#778899", "#AABBCC"], "lineWidthPt": 4, "markerSizePt": 6, "showMarkers": False, "background": "#F2F4F7", "backgroundOpacity": 0.5,
         "frameBorder": {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 2, "dash": "dashed", "color": "#CC0000"},
         "plotArea": {"background": "#E6F4EA", "opacity": 0.8, "frameBorder": {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": "#1D2939"}},
         "titleStyle": {"fontFamily": "Georgia", "fontSizePt": 18, "color": "#AA3300", "bold": False}, "legendStyle": {"color": "#445566", "fontSizePt": 9},
         "showGridlines": False, "description": {"show": True, "position": "top", "style": {"fontSizePt": 10, "italic": True}}, "dataLabels": {"show": True, "position": "above", "content": "value", "fontSizePt": 9}}


def catalogue(themes_graphiques=None):
    c = copy.deepcopy(themes._DEFAULT)
    if themes_graphiques is not None:
        c["chartThemes"] = themes_graphiques
    return c


CAS = [("sans chartThemes (ancien catalogue)", None, True), ("liste vide", [], True), ("thème complet", [{"id": "t1", "name": "T", "style": STYLE}], True),
       ("style vide", [{"id": "t1", "name": "T", "style": {}}], True),
       ("couleur invalide", [{"id": "t1", "name": "T", "style": {"palette": ["#12345"]}}], False),
       ("palette vide", [{"id": "t1", "name": "T", "style": {"palette": []}}], False),
       ("palette de 13", [{"id": "t1", "name": "T", "style": {"palette": ["#112233"] * 13}}], False),
       ("opacité > 1", [{"id": "t1", "name": "T", "style": {"backgroundOpacity": 1.5}}], False),
       ("NaN", [{"id": "t1", "name": "T", "style": {"lineWidthPt": float("nan")}}], False),
       ("limite d'axe (donnée)", [{"id": "t1", "name": "T", "style": {"axisY": {"min": 0, "max": 10}}}], False),
       ("série (donnée)", [{"id": "t1", "name": "T", "style": {"seriesStyles": {"s1": {"color": "#112233"}}}}], False),
       ("clé inconnue", [{"id": "t1", "name": "T", "style": {"foo": 1}}], False),
       ("identifiant dupliqué", [{"id": "t1", "name": "A", "style": {}}, {"id": "t1", "name": "B", "style": {}}], False),
       ("nom vide", [{"id": "t1", "name": " ", "style": {}}], False),
       ("champ en trop", [{"id": "t1", "name": "T", "style": {}, "extra": 1}], False),
       ("contour de traçage sans quatre côtés", [{"id": "t1", "name": "T", "style": {"plotArea": {"frameBorder": {"enabled": True, "widthPt": 1}}}}], False),
       ("bordure invalide", [{"id": "t1", "name": "T", "style": {"frameBorder": {"widthPt": 99}}}], False),
       ("texte : clé inconnue", [{"id": "t1", "name": "T", "style": {"titleStyle": {"zoom": 1}}}], False)]


# D3 (micro-patch) : corpus étendu — null, types, énumérations, bornes, contenu métier interdit ; chaque cas = (nom, style, valide)
BORD = {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": "#1D2939"}
STYLES = [
    ("propriété facultative absente", {"titleStyle": {"fontSizePt": 18}}, True),
    ("historique legendStyle seul", {"legendStyle": {"color": "#445566"}}, True),
    ("palette d'une couleur", {"palette": ["#112233"]}, True), ("palette de douze couleurs", {"palette": ["#112233"] * 12}, True),
    ("palette null", {"palette": None}, False), ("palette contenant null", {"palette": ["#112233", None]}, False),
    ("palette : chaîne", {"palette": "#112233"}, False), ("couleur sans dièse", {"palette": ["112233"]}, False),
    ("plotArea null", {"plotArea": None}, False), ("plotArea vide", {"plotArea": {}}, True), ("plotArea : clé inconnue", {"plotArea": {"x": 1}}, False),
    ("plotArea : fond null", {"plotArea": {"background": None}}, True), ("plotArea : opacité null", {"plotArea": {"opacity": None}}, False),
    ("titleStyle null", {"titleStyle": None}, False), ("taille de titre null", {"titleStyle": {"fontSizePt": None}}, False),
    ("taille de titre 2", {"titleStyle": {"fontSizePt": 2}}, True), ("taille de titre 200", {"titleStyle": {"fontSizePt": 200}}, True),
    ("taille de titre 0,9", {"titleStyle": {"fontSizePt": 0.9}}, False), ("taille de titre 4001", {"titleStyle": {"fontSizePt": 4001}}, False),
    ("taille de titre 4000", {"titleStyle": {"fontSizePt": 4000}}, True),
    ("taille de titre booléenne", {"titleStyle": {"fontSizePt": True}}, False), ("taille de titre chaîne", {"titleStyle": {"fontSizePt": "18"}}, False),
    ("couleur de texte null (aucune)", {"titleStyle": {"color": None}}, True), ("surlignage null", {"legendStyle": {"highlightColor": None}}, True),
    ("gras sous forme de chaîne", {"titleStyle": {"bold": "false"}}, False), ("italique null", {"titleStyle": {"italic": None}}, False),
    ("police numérique", {"titleStyle": {"fontFamily": 42}}, False), ("police vide", {"titleStyle": {"fontFamily": ""}}, False),
    ("police avec caractère interdit", {"titleStyle": {"fontFamily": "Ar<ial"}}, False), ("police valide", {"titleStyle": {"fontFamily": "Segoe UI"}}, True),
    ("alignement inconnu", {"titleStyle": {"align": "nonsense"}}, False), ("alignement valide", {"legendStyle": {"align": "center"}}, True),
    ("bordure valide", {"frameBorder": BORD}, True), ("bordure null", {"frameBorder": None}, False),
    ("bordure : couleur null", {"frameBorder": {"color": None}}, False), ("bordure : épaisseur null", {"frameBorder": {"widthPt": None}}, False),
    ("bordure : épaisseur 0,25", {"frameBorder": {"widthPt": 0.25}}, True), ("bordure : épaisseur 12", {"frameBorder": {"widthPt": 12}}, True),
    ("bordure : épaisseur 0,2", {"frameBorder": {"widthPt": 0.2}}, False), ("bordure : épaisseur 12,5", {"frameBorder": {"widthPt": 12.5}}, False),
    ("bordure : style inconnu", {"frameBorder": {"dash": "wavy"}}, False), ("bordure : enabled chaîne", {"frameBorder": {"enabled": "yes"}}, False),
    ("bordure : côté inconnu", {"frameBorder": {"sides": {"top": True, "diagonal": True}}}, False),
    ("bordure : côté non booléen", {"frameBorder": {"sides": {"top": 1}}}, False), ("bordure : sides null", {"frameBorder": {"sides": None}}, False),
    ("bordure : côtés partiels (cadre)", {"frameBorder": {"sides": {"top": True}}}, True),
    ("zone de tracé : bordure valide", {"plotArea": {"frameBorder": BORD}}, True),
    ("zone de tracé : un côté inconnu en plus", {"plotArea": {"frameBorder": {**BORD, "sides": {**BORD["sides"], "diagonal": True}}}}, False),
    ("zone de tracé : côté désactivé", {"plotArea": {"frameBorder": {**BORD, "sides": {**BORD["sides"], "left": False}}}}, False),
    ("épaisseur de trait 0,5", {"lineWidthPt": 0.5}, True), ("épaisseur de trait 12", {"lineWidthPt": 12}, True), ("épaisseur de trait 0,4", {"lineWidthPt": 0.4}, False),
    ("épaisseur de trait 12,1", {"lineWidthPt": 12.1}, False), ("épaisseur de trait null", {"lineWidthPt": None}, False), ("épaisseur de trait booléenne", {"lineWidthPt": True}, False),
    ("marqueur 1", {"markerSizePt": 1}, True), ("marqueur 20", {"markerSizePt": 20}, True), ("marqueur 0,9", {"markerSizePt": 0.9}, False), ("marqueur 21", {"markerSizePt": 21}, False),
    ("marqueur booléen", {"markerSizePt": False}, False), ("marqueurs en chaîne", {"showMarkers": "true"}, False), ("marqueurs null", {"showMarkers": None}, False),
    ("quadrillage booléen", {"showGridlines": False}, True), ("quadrillage entier", {"showGridlines": 0}, False),
    ("fond null", {"background": None}, True), ("fond invalide", {"background": "red"}, False),
    ("opacité 0", {"backgroundOpacity": 0}, True), ("opacité 1", {"backgroundOpacity": 1}, True), ("opacité -0,1", {"backgroundOpacity": -0.1}, False), ("opacité null", {"backgroundOpacity": None}, False),
    ("police générale numérique", {"fontFamily": 3}, False), ("police générale null", {"fontFamily": None}, False), ("taille générale null", {"fontSizePt": None}, False),
    ("description : apparence valide", {"description": {"show": True, "position": "bottom", "style": {"color": "#445566"}}}, True),
    ("description : texte métier", {"description": {"show": True, "text": "Performance 2025 : +12 %"}}, False),
    ("description null", {"description": None}, False), ("description : position inconnue", {"description": {"position": "diagonal"}}, False),
    ("description : style invalide", {"description": {"style": {"bold": "x"}}}, False), ("description : clé arbitraire", {"description": {"valeurs": [1, 2]}}, False),
    ("étiquettes : apparence valide", {"dataLabels": {"show": True, "position": "outsideEnd", "content": "percent", "fontSizePt": 8, "color": "#112233", "lastPointOnly": False, "hideAll": False}}, True),
    ("étiquettes : taille 4000 pt (P11-16)", {"dataLabels": {"show": True, "fontSizePt": 4000}}, True), ("étiquettes : taille 1 pt (P11-16)", {"dataLabels": {"fontSizePt": 1}}, True),
    ("étiquettes : taille 4001 pt", {"dataLabels": {"fontSizePt": 4001}}, False), ("étiquettes : taille 0,9 pt", {"dataLabels": {"fontSizePt": 0.9}}, False),
    ("étiquettes : format financier", {"dataLabels": {"show": True, "format": {"kind": "currency", "decimals": 2, "currency": "EUR"}}}, False),
    ("étiquettes null", {"dataLabels": None}, False), ("étiquettes : position inconnue", {"dataLabels": {"position": "everywhere"}}, False),
    ("étiquettes : contenu inconnu", {"dataLabels": {"content": "formule"}}, False), ("étiquettes : show chaîne", {"dataLabels": {"show": "yes"}}, False),
    ("étiquettes : taille null", {"dataLabels": {"fontSizePt": None}}, False), ("étiquettes : valeurs intégrées", {"dataLabels": {"values": [1, 2, 3]}}, False),
    ("propriété arbitraire", {"onClick": "x"}, False), ("séries financières intégrées", {"series": [{"label": "A", "cachedPoints": [{"x": "a", "y": 1}]}]}, False),
    ("liaison DataLoader intégrée", {"bindings": [{"bindingId": "b1"}]}, False), ("limites d'axe intégrées", {"axisY": {"min": 0, "max": 10}}, False),
    ("formule intégrée", {"title": "=SUM(A1:A3)"}, False), ("identifiant d'objet réel", {"elementId": "e1"}, False), ("style non objet", [], False),
]
CAS_STYLES = [(nom, [{"id": "t1", "name": "T", "style": st}], v) for nom, st, v in STYLES]


# Intégration (batch 10) : D6 parité Unicode, D7 noms historiques, quadrillage / axes / colonnes / marqueurs
def _t(nom_theme, style=None):
    return [{"id": "t1", "name": nom_theme, "style": style if style is not None else {}}]


STYLES_B10 = [
    ("quadrillage : apparence des deux rôles", {"gridlines": {"value": {"color": "#112233", "widthPt": 1.5, "dash": "dash", "intensity": "light"}, "category": {"show": True, "color": "#445566", "widthPt": 0.25, "dash": "dot", "intensity": "full"}}}, True),
    ("quadrillage : vide", {"gridlines": {}}, True), ("quadrillage null", {"gridlines": None}, False),
    ("quadrillage : fréquence every interdite", {"gridlines": {"category": {"every": 2}}}, False),
    ("quadrillage : intermédiaires minor interdits", {"gridlines": {"value": {"minor": True}}}, False),
    ("quadrillage : show sur les valeurs refusé (showGridlines)", {"gridlines": {"value": {"show": True}}}, False),
    ("quadrillage : épaisseur 6", {"gridlines": {"value": {"widthPt": 6}}}, True), ("quadrillage : épaisseur 6,1", {"gridlines": {"value": {"widthPt": 6.1}}}, False),
    ("quadrillage : épaisseur 0,2", {"gridlines": {"value": {"widthPt": 0.2}}}, False), ("quadrillage : style inconnu", {"gridlines": {"value": {"dash": "dashed"}}}, False),
    ("quadrillage : intensité inconnue", {"gridlines": {"category": {"intensity": "strong"}}}, False), ("quadrillage : couleur null", {"gridlines": {"value": {"color": None}}}, False),
    ("quadrillage : rôle inconnu", {"gridlines": {"horizontal": {}}}, False), ("quadrillage : show chaîne", {"gridlines": {"category": {"show": "true"}}}, False),
    ("axes : style des libellés X et Y", {"axisX": {"labelStyle": {"fontFamily": "Arial", "fontSizePt": 9, "color": "#445566", "bold": True}}, "axisY": {"labelStyle": {"fontSizePt": 12}}}, True),
    ("axes : bornes interdites", {"axisY": {"min": 0}}, False), ("axes : format interdit", {"axisY": {"format": {"kind": "number"}}}, False),
    ("axes : titre interdit", {"axisX": {"title": "Dates"}}, False), ("axes : graduations interdites", {"axisX": {"ticks": {"majorStep": 2}}}, False),
    ("axes : axe null", {"axisX": None}, False), ("axes : labelStyle null", {"axisX": {"labelStyle": None}}, False),
    ("axes : taille 0,9", {"axisY": {"labelStyle": {"fontSizePt": 0.9}}}, False), ("axes : police numérique", {"axisY": {"labelStyle": {"fontFamily": 4}}}, False),
    ("axes : clé inconnue du style", {"axisY": {"labelStyle": {"zoom": 2}}}, False),
    ("colonnes : espacement 0", {"gapWidthPct": 0}, True), ("colonnes : espacement 500", {"gapWidthPct": 500}, True), ("colonnes : espacement 150,5", {"gapWidthPct": 150.5}, True),
    ("colonnes : espacement -1", {"gapWidthPct": -1}, False), ("colonnes : espacement 501", {"gapWidthPct": 501}, False),
    ("colonnes : espacement null", {"gapWidthPct": None}, False), ("colonnes : espacement booléen", {"gapWidthPct": False}, False), ("colonnes : espacement chaîne", {"gapWidthPct": "100"}, False),
    ("police de 40 émojis (80 unités UTF-16)", {"fontFamily": "😀" * 40}, True), ("police de 64 émojis", {"fontFamily": "😀" * 64}, True), ("police de 65 émojis", {"fontFamily": "😀" * 65}, False),
    ("police de 64 caractères", {"titleStyle": {"fontFamily": "a" * 64}}, True), ("police de 65 caractères", {"titleStyle": {"fontFamily": "a" * 65}}, False),
]
NOMS_B10 = [
    ("nom : U+FEFF seul", _t("﻿"), False), ("nom : espace insécable seul", _t(" "), False), ("nom : espace sans chasse U+200B seul", _t("​"), False),
    ("nom : séparateur de ligne U+2028 seul", _t(" "), False), ("nom : tabulation seule", _t("\t"), False),
    ("nom historique avec espaces autour (valide)", _t("  Reporting  "), True), ("nom : lettre entre espaces invisibles", _t("﻿A​"), True),
    ("nom : 80 émojis", _t("😀" * 80), True), ("nom : 81 émojis", _t("😀" * 81), False), ("nom : 80 lettres", _t("a" * 80), True), ("nom : 81 lettres", _t("a" * 81), False),
    ("nom : caractère de contrôle", _t("A\u0007B"), False), ("nom : vide", _t(""), False),
]
CAS_STYLES += [(nom, _t("T", st), v) for nom, st, v in STYLES_B10] + NOMS_B10
