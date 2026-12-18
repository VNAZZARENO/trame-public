"""Génère les fixtures communes du contrat poc-2 (v1.1). Données 100 % synthétiques (tickers fictifs « ZZ… XX »).

Usage : python gen_fixtures.py <dossier_sortie> [<dossier_sortie_2> ...]
Le résultat attendu de la migration est construit ICI, élément par élément (pas par contrats.js) :
le test navigateur compare ensuite migrateProject(poc1_complet) à ce fichier.
"""
import copy
import json
import sys
from pathlib import Path

CR, LF, TAB = chr(13), chr(10), chr(9)
DATE = "2026-10-16T09:00:00Z"
SERIE_ACTIONS = "fixture_actions|ZZAP XX|PX_LAST"
SERIE_TAUX = "fixture_taux|ZZTX10 XX|YIELD"
SERIE_VOL = "fixture_actions|ZZAP XX|VOL_1Y"
SERIE_CREDIT = "fixture_credit|ZZCRE XX|SPREAD"
IMG_FICHIER = "api/images/0123456789abcdef01234567.png"
IMG_DONNEES = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def fmt(kind, decimals=0, currency=None):
    return {"kind": kind, "decimals": decimals, "currency": currency}


def layout(x, y, w, h, rot=0):
    return {"x": x, "y": y, "width": w, "height": h, "rotation": rot}


def element(eid, kind, name, lay, content, style, bindings=None, origin="pptx-import"):
    return {"elementId": eid, "kind": kind, "name": name, "description": None, "layout": lay, "locked": False,
            "detection": {"detected": kind in ("chart", "table", "text"), "origin": origin},
            "bindings": bindings or [], "content": content, "style": style}


def text_style(size=18, **extra):
    st = {"fontFamily": "Calibri", "fontSizePt": size, "bold": False, "italic": False, "underline": False,
          "color": "#101828", "align": "left", "verticalAlign": "top", "background": None}
    st.update(extra)
    return st


def para(text, **extra):
    p = {"runs": [{"text": text, "style": {}}], "level": 0, "list": None}
    p.update(extra)
    return p


def projet(version, pid, name, slides):
    return {"schemaVersion": version, "projectId": pid, "name": name, "isMock": False, "sourceKind": "import",
            "importedFileName": "fixture_synthetique.pptx", "createdBy": {"userId": None, "displayName": "Fixture"},
            "createdAt": DATE, "updatedAt": DATE, "generatedAt": None,
            "slideSize": {"aspectRatio": "16:9", "widthPt": 960, "heightPt": 540},
            "trame": {"mainteneur": "Fixture", "suppleant": None, "noteFixture": "champ Trame conservé tel quel"},
            "slides": slides}


def table_style(cols, **extra):
    st = {"fontFamily": "Calibri", "fontSizePt": 11, "headerBackground": "#1D4274", "headerColor": "#FFFFFF",
          "bodyColor": "#101828", "borderColor": "#DFE4EA", "zebra": True, "showHeader": True,
          "columnStyles": {c: {"align": "left" if i == 0 else "right", "widthRatio": None if i else 0.4,
                               "format": fmt("text") if i == 0 else fmt("percent", 1)} for i, c in enumerate(cols)}}
    st.update(extra)
    return st


def chart_style(title, series_styles, **extra):
    st = {"title": title, "showTitle": True, "showLegend": True, "legendPosition": "bottom", "fontFamily": "Calibri",
          "fontSizePt": 11, "background": None, "showGridlines": True,
          "axisX": {"show": True, "title": None, "format": fmt("date")},
          "axisY": {"show": True, "title": None, "min": None, "max": None, "format": fmt("number", 1)},
          "seriesStyles": series_styles}
    st.update(extra)
    return st


def points(values, start_month=4):
    fins = {4: "30", 5: "31", 6: "30", 7: "31", 8: "31", 9: "30"}
    return [{"x": "2026-%02d-%s" % (m, fins[m]), "y": v} for m, v in zip(range(start_month, start_month + len(values)), values)]


# ---------------------------------------------------------------------------------------------------------------
# poc1_complet : projet poc-1 synthétique couvrant tous les cas de migration
# ---------------------------------------------------------------------------------------------------------------
TEXTE_MULTI = "Ligne 1" + CR + LF + "Ligne 2" + CR + "Ligne 3" + LF + LF + "Ligne 5" + LF
TEXTE_MULTI_NORM = "Ligne 1" + LF + "Ligne 2" + LF + "Ligne 3" + LF + LF + "Ligne 5" + LF


def poc1_complet():
    s1 = [
        element("el-p1-titre", "text", "Titre", layout(0.05, 0.04, 0.9, 0.1),
                {"text": "Synthèse mensuelle — fonds fictifs"}, text_style(28, bold=True, color="#0F2340")),
        element("el-p1-multi", "text", "Commentaire", layout(0.05, 0.16, 0.4, 0.3),
                {"text": TEXTE_MULTI}, text_style(14)),
        element("el-p1-vide", "text", "Zone vide", layout(0.5, 0.16, 0.2, 0.1), {"text": ""}, text_style(12)),
        element("el-p1-tab", "table", "Performances", layout(0.05, 0.5, 0.45, 0.3),
                {"columns": [{"columnKey": "c1", "header": "Fonds"}, {"columnKey": "c2", "header": "Perf. 1 an"}],
                 "rows": [{"rowKey": "r1", "cells": {"c1": {"value": "ZZ Actions Monde", "bindingId": None},
                                                     "c2": {"value": 4.2, "bindingId": "bnd-p1-cell"}}},
                          {"rowKey": "r2", "cells": {"c1": {"value": "ZZ Crédit", "bindingId": None},
                                                     "c2": {"value": None, "bindingId": None}}}]},
                table_style(["c1", "c2"], legacyNote="clé inconnue de style conservée"),
                bindings=[{"bindingId": "bnd-p1-cell", "role": "cell", "label": "ZZAP XX — dernier cours",
                           "seriesId": SERIE_ACTIONS, "universeId": "fixture_actions"}]),
        element("el-p1-graph", "chart", "Évolution", layout(0.52, 0.5, 0.43, 0.42),
                {"chartType": "line", "xKind": "date", "series": [
                    {"seriesKey": "s1", "label": "ZZAP XX", "bindingId": "bnd-p1-s1",
                     "cachedPoints": points([100, 102.4, 101.1, 104.8, 103.9, 106.2])},
                    {"seriesKey": "s2", "label": "Référence libre", "bindingId": "bnd-p1-s2",
                     "cachedPoints": points([100, 101, None, 102.5, 102, 103])}]},
                chart_style("Évolution base 100", {"s1": {"color": "#2A78D6", "lineWidthPt": 2, "showMarkers": False},
                                                   "s2": {"color": "#98A2B3", "lineWidthPt": 1.5, "showMarkers": True}}),
                bindings=[{"bindingId": "bnd-p1-s1", "role": "series", "label": "ZZAP XX", "seriesId": SERIE_ACTIONS,
                           "universeId": "fixture_actions"},
                          {"bindingId": "bnd-p1-s2", "role": "series", "label": "Référence libre", "seriesId": None,
                           "universeId": None}]),
    ]
    s2 = [
        element("el-p1-forme", "shape", "Bandeau", layout(-0.05, 0.9, 1.1, 0.12, 2),
                {"shapeType": "rect"}, {"fill": "#DCE6F5", "stroke": "url(https://exemple.invalid/x)",
                                        "strokeWidthPt": 1, "fillOpacity": 0.5}),
        element("el-p1-image", "image", "Logo", layout(0.8, 0.05, 0.15, 0.1),
                {"src": IMG_FICHIER, "alt": "Logo fictif", "fileName": "logo.png"}, {"objectFit": "contain"}),
        element("el-p1-image-ext", "image", "Image externe", layout(0.6, 0.05, 0.15, 0.1),
                {"src": "javascript:alert(1)", "alt": "", "fileName": None}, {"objectFit": "contain"}),
        element("el-p1-couleurs", "text", "Couleurs invalides", layout(0.05, 0.3, 0.5, 0.2),
                {"text": "Texte" + TAB + "tabulé"}, text_style(16, color="rgb(0,0,0)", background="")),
        element("el-p1-barres", "chart", "Répartition", layout(0.55, 0.3, 0.4, 0.4),
                {"chartType": "column", "xKind": "category", "series": [
                    {"seriesKey": "s1", "label": "Poids", "bindingId": "bnd-p1-bar",
                     "cachedPoints": [{"x": "Actions", "y": 42.5}, {"x": "Obligations", "y": 37}, {"x": "Monétaire", "y": 20.5}]}]},
                chart_style("Allocation", {"s1": {"color": "#1BAF7A", "lineWidthPt": 2, "showMarkers": False}},
                            axisX={"show": True, "title": None, "format": fmt("text")}),
                bindings=[{"bindingId": "bnd-p1-bar", "role": "series", "label": "Poids", "seriesId": None, "universeId": None}]),
    ]
    s2[0]["x-extension"] = {"note": "clé inconnue d'élément conservée", "valeurs": [1, 2, 3]}
    slides = [{"slideId": "sld-p1-01", "name": "Synthèse", "background": "#FFFFFF", "elements": s1},
              {"slideId": "sld-p1-02", "name": None, "background": "red", "elements": s2},
              {"slideId": "sld-p1-03", "name": "Vide", "background": None, "elements": []}]
    return projet("poc-1", "prj-fixture-poc1", "Fixture poc-1 complète", slides)


def migre_attendu(p1):
    """Résultat attendu de M1–M6, écrit explicitement (indépendant de contrats.js)."""
    p = copy.deepcopy(p1)
    p["schemaVersion"] = "poc-2"
    el = {e["elementId"]: e for s in p["slides"] for e in s["elements"]}
    el["el-p1-titre"]["content"]["paragraphs"] = [para("Synthèse mensuelle — fonds fictifs")]
    el["el-p1-multi"]["content"] = {"text": TEXTE_MULTI_NORM, "paragraphs": [
        para("Ligne 1"), para("Ligne 2"), para("Ligne 3"), para(""), para("Ligne 5"), para("")]}
    el["el-p1-vide"]["content"]["paragraphs"] = [para("")]
    el["el-p1-couleurs"]["content"]["paragraphs"] = [para("Texte" + TAB + "tabulé")]
    el["el-p1-couleurs"]["style"]["color"] = None
    el["el-p1-couleurs"]["style"]["background"] = None
    el["el-p1-forme"]["style"]["stroke"] = None
    el["el-p1-image-ext"]["content"]["src"] = None
    p["slides"][1]["background"] = None
    # P5 (décisions A1/A2) : en-tête affiché → 1re ligne r0 aux styles explicites ; bandes → fond de ligne
    tab = el["el-p1-tab"]
    tab["content"]["rows"].insert(0, {"rowKey": "r0", "cells": {"c1": {"value": "Fonds", "bindingId": None},
                                                                "c2": {"value": "Perf. 1 an", "bindingId": None}}})
    st = tab["style"]
    st["rowStyles"] = {"r2": {"background": "#F5F7FA"},
                       "r0": {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "heightPt": 17.95}}
    st["cellStyles"] = {"r0": {"c1": {"format": fmt("text")}, "c2": {"format": fmt("text")}}}
    del st["headerBackground"], st["headerColor"]
    st["showHeader"], st["zebra"] = False, False
    return p


def rapport_attendu():
    def ch(slide, eid, path, action, **kw):
        c = {"slideId": slide, "elementId": eid, "path": path, "action": action}
        c.update(kw)
        return c
    added = "texte structuré poc-2 (une ligne = un paragraphe)"
    couleur = "couleur non conforme (#RRGGBB attendu)"
    entete = "tableau sans en-tête (P5) : rendu conservé en styles explicites"
    return {"from": "poc-1", "to": "poc-2", "changes": [
        ch(None, None, "schemaVersion", "version", before="poc-1", after="poc-2"),
        ch("sld-p1-01", "el-p1-titre", "content.paragraphs", "added", reason=added),
        ch("sld-p1-01", "el-p1-multi", "content.text", "normalized", before=TEXTE_MULTI, after=TEXTE_MULTI_NORM,
           reason="retours chariot remplacés par des sauts de ligne"),
        ch("sld-p1-01", "el-p1-multi", "content.paragraphs", "added", reason=added),
        ch("sld-p1-01", "el-p1-vide", "content.paragraphs", "added", reason=added),
        ch("sld-p1-01", "el-p1-tab", "content.rows.@r0", "added", reason=entete),
        ch("sld-p1-01", "el-p1-tab", "style.showHeader", "converted", before=True, after=False, reason=entete),
        ch("sld-p1-01", "el-p1-tab", "style.zebra", "converted", before=True, after=False, reason=entete),
        ch("sld-p1-01", "el-p1-tab", "style.rowStyles", "added", reason=entete,
           after={"r2": {"background": "#F5F7FA"}, "r0": {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "heightPt": 17.95}}),
        ch("sld-p1-01", "el-p1-tab", "style.cellStyles", "added", reason=entete,
           after={"r0": {"c1": {"format": fmt("text")}, "c2": {"format": fmt("text")}}}),
        ch("sld-p1-01", "el-p1-tab", "style.headerBackground", "removed", before="#1D4274", reason=entete),
        ch("sld-p1-01", "el-p1-tab", "style.headerColor", "removed", before="#FFFFFF", reason=entete),
        ch("sld-p1-02", None, "background", "replaced", before="red", after=None, reason=couleur),
        ch("sld-p1-02", "el-p1-forme", "style.stroke", "replaced", before="url(https://exemple.invalid/x)", after=None, reason=couleur),
        ch("sld-p1-02", "el-p1-image-ext", "content.src", "replaced", before="javascript:alert(1)", after=None,
           reason="adresse d'image non conforme (fichier Trame ou données intégrées attendus)"),
        ch("sld-p1-02", "el-p1-couleurs", "content.paragraphs", "added", reason=added),
        ch("sld-p1-02", "el-p1-couleurs", "style.color", "replaced", before="rgb(0,0,0)", after=None, reason=couleur),
        ch("sld-p1-02", "el-p1-couleurs", "style.background", "replaced", before="", after=None, reason=couleur),
    ]}


def poc1_refus():
    base = poc1_complet()

    def variante(nom, regle, fn):
        p = copy.deepcopy(base)
        fn(p)
        return {"nom": nom, "regle": regle, "projet": p}

    def texte(p):
        return p["slides"][0]["elements"][0]

    return {"description": "Projets poc-1 dont la migration doit être REFUSÉE en entier (aucun projet partiel).",
            "cas": [
                variante("version inconnue", "M0", lambda p: p.__setitem__("schemaVersion", "poc-0")),
                variante("version absente", "M0", lambda p: p.pop("schemaVersion")),
                variante("slides non tableau", "M0", lambda p: p.__setitem__("slides", {"sld-p1-01": {}})),
                variante("elements absent", "M0", lambda p: p["slides"][0].pop("elements")),
                variante("élément non objet", "M0", lambda p: p["slides"][0]["elements"].append("texte")),
                variante("texte sans content.text", "A1", lambda p: texte(p)["content"].pop("text")),
                variante("content.text null", "A1", lambda p: texte(p)["content"].__setitem__("text", None)),
                variante("content.text nombre", "A1", lambda p: texte(p)["content"].__setitem__("text", 12)),
                variante("texte sans content", "A1", lambda p: texte(p).pop("content")),
                variante("paragraphs déjà présent en poc-1", "M3",
                         lambda p: texte(p)["content"].__setitem__("paragraphs", [para("autre texte")])),
            ]}


# ---------------------------------------------------------------------------------------------------------------
# poc2_complet : projet poc-2 valide utilisant tous les nouveaux champs
# ---------------------------------------------------------------------------------------------------------------
def texte_riche():
    paras = [
        {"runs": [{"text": "Chiffre d'affaires ", "style": {"bold": True, "color": "#0F2340"}},
                  {"text": "en hausse", "style": {"italic": True, "underline": True, "highlightColor": "#FFF4CC"}},
                  {"text": " de 4,2 %", "style": {"fontFamily": "Arial", "fontSizePt": 20}},
                  {"text": "1", "style": {"baseline": "super"}},
                  {"text": " (ancien objectif barré)", "style": {"strike": True}},
                  {"text": "2", "style": {"baseline": "sub"}}],
         "level": 0, "list": None, "align": "center", "spaceBeforePt": 0, "spaceAfterPt": 6,
         "lineSpacing": {"mode": "multiple", "value": 1.15}},
        {"runs": [{"text": "Points clés", "style": {}}], "level": 0, "list": None, "align": "justify",
         "indent": {"leftPt": 0, "firstLinePt": 18}, "lineSpacing": {"mode": "exact", "value": 24}},
        {"runs": [{"text": "Europe", "style": {}}], "level": 0,
         "list": {"type": "bullet", "char": None, "font": None, "color": None, "sizeRatio": None}},
        {"runs": [{"text": "Allemagne", "style": {}}], "level": 1,
         "list": {"type": "bullet", "char": "–", "font": "Arial", "color": "#2A78D6", "sizeRatio": 1.2},
         "indent": {"leftPt": 54, "firstLinePt": -27}},
        {"runs": [{"text": "Ligne 1" + LF + "suite après saut de ligne" + TAB + "et tabulation", "style": {}}],
         "level": 2, "list": {"type": "bullet"}},
        {"runs": [{"text": "Premier", "style": {}}], "level": 0, "list": {"type": "number", "format": "arabicPeriod", "start": 1}},
        {"runs": [{"text": "Deuxième", "style": {}}], "level": 0, "list": {"type": "number", "format": "arabicPeriod", "start": 1}},
        {"runs": [{"text": "Sous-point", "style": {}}], "level": 1, "list": {"type": "number", "format": "alphaLcParenR", "start": 3}},
        {"runs": [{"text": "", "style": {}}], "level": 0, "list": None},
    ]
    for i, f in enumerate(["arabicParenR", "alphaLcPeriod", "alphaUcPeriod", "romanLcPeriod", "romanUcPeriod"]):
        paras.append({"runs": [{"text": "Format " + f, "style": {}}], "level": 3 + i, "list": {"type": "number", "format": f}})
    paras.append({"runs": [{"text": "Niveau maximal", "style": {}}], "level": 8, "list": None,
                  "align": None, "indent": None, "spaceBeforePt": None, "spaceAfterPt": None, "lineSpacing": None})
    texte = LF.join("".join(r["text"] for r in p["runs"]) for p in paras)
    return element("el-p2-riche", "text", "Texte riche", layout(0.05, 0.05, 0.5, 0.6),
                   {"paragraphs": paras, "text": texte}, text_style(16), origin="user-inserted")


def texte_simple():
    return element("el-p2-simple", "text", "Titre", layout(0.05, 0.7, 0.5, 0.1),
                   {"text": "Titre simple" + LF + "deuxième ligne",
                    "paragraphs": [para("Titre simple"), para("deuxième ligne")]}, text_style(24, bold=True))


def tableau_style():
    cols = ["c1", "c2", "c3"]
    st = table_style(cols)
    st.update({
        "headerBold": False,
        "border": {"widthPt": 0.75, "dash": "dashed", "inner": "all", "outer": True},
        "rowStyles": {"r1": {"background": "#F2F4F7", "color": None, "bold": True, "heightPt": 24},
                      "r3": {"heightPt": None}},
        "cellStyles": {"r1": {"c2": {"background": "#FFF4CC", "bold": True, "italic": False, "underline": True,
                                     "fontSizePt": 12, "align": "center", "verticalAlign": "middle",
                                     "color": "#B42318",
                                     "borders": {"top": None, "right": {"widthPt": 0, "dash": "solid", "color": None},
                                                 "bottom": {"widthPt": 1.5, "dash": "dotted", "color": "#B42318"}}}},
                       "r2": {"c3": {"format": fmt("bps", 0)}}},   # v1.5 (proposition) : format propre à une cellule

    })
    # P5 : un tableau poc-2 à jour n'a plus d'en-tête ni de bandes (anciennes clés : migration poc2._sans_entete)
    for k in ("headerBackground", "headerColor", "headerBold"):
        del st[k]
    st["showHeader"], st["zebra"] = False, False

    def cell(v, b=None):
        return {"value": v, "bindingId": b}
    content = {"columns": [{"columnKey": "c1", "header": "Fonds"}, {"columnKey": "c2", "header": "Perf. 1 an"},
                           {"columnKey": "c3", "header": "Volatilité"}],
               "rows": [{"rowKey": "r1", "cells": {"c1": cell("ZZ Actions Monde"), "c2": cell(4.2, "bnd-p2-cell"), "c3": cell(12.4)}},
                        {"rowKey": "r2", "cells": {"c1": cell("ZZ Crédit (2 lignes)"), "c2": cell(1.1), "c3": cell(3.2)}},
                        {"rowKey": "r3", "cells": {"c1": cell(""), "c2": cell(None), "c3": cell(2.9)}}],
               "merges": [{"rowKey": "r2", "columnKey": "c1", "rowSpan": 2, "colSpan": 1}]}
    return element("el-p2-tab", "table", "Tableau stylé", layout(0.57, 0.05, 0.4, 0.3), content, st,
                   bindings=[{"bindingId": "bnd-p2-cell", "role": "cell", "label": "ZZAP XX — perf. 1 an",
                              "seriesId": SERIE_ACTIONS, "universeId": "fixture_actions"}])


def camembert(eid, ctype, hole, values, linked=True):
    noms = ["Actions", "Obligations", "Monétaire"]
    couleurs = ["#2A78D6", "#1BAF7A", "#F79009"]
    slices = [{"sliceKey": "p%d" % (i + 1), "label": noms[i], "value": v,
               "bindingId": ("bnd-%s-p1" % eid) if (linked and i == 0) else None} for i, v in enumerate(values)]
    st = chart_style("Allocation " + ctype, {}, showGridlines=False,
                     sliceStyles={s["sliceKey"]: {"color": couleurs[i]} for i, s in enumerate(slices)},
                     pie={"startAngleDeg": 90, "holeRatio": hole, "sort": "desc"},
                     dataLabels={"show": True, "position": "outsideEnd", "content": "categoryPercent",
                                 "format": fmt("percent", 0), "fontSizePt": 9, "color": "#344054", "lastPointOnly": False})
    bindings = [{"bindingId": "bnd-%s-p1" % eid, "role": "cell", "label": "Poids actions",
                 "seriesId": SERIE_ACTIONS, "universeId": "fixture_actions"}] if linked else []
    return element(eid, "chart", "Camembert", layout(0.05, 0.05, 0.3, 0.4),
                   {"chartType": ctype, "xKind": "category", "series": [], "slices": slices}, st, bindings=bindings)


def nuage():
    pts = [{"x": 12.4, "y": 3.1, "date": "2026-08-31"}, {"x": 9.8, "y": 2.2, "date": "2026-09-30"}, {"x": 15, "y": -1.5}]
    st = chart_style("Rendement / volatilité", {"s1": {"color": "#2A78D6", "lineWidthPt": 2, "showMarkers": True,
                                                       "markerSizePt": 6, "showLine": False}},
                     axisX={"show": True, "title": "Volatilité 1 an", "min": 0, "max": 20, "format": fmt("number", 1)})
    content = {"chartType": "scatter", "xKind": "number", "series": [
        {"seriesKey": "s1", "label": "ZZAP XX", "bindingId": "bnd-p2-y", "xSource": {"bindingId": "bnd-p2-x", "label": "Volatilité 1 an"},
         "cachedPoints": pts}]}
    return element("el-p2-nuage", "chart", "Nuage XY", layout(0.37, 0.05, 0.3, 0.4), content, st,
                   bindings=[{"bindingId": "bnd-p2-y", "role": "series", "label": "ZZAP XX — rendement", "seriesId": SERIE_ACTIONS, "universeId": "fixture_actions"},
                             {"bindingId": "bnd-p2-x", "role": "series", "label": "ZZAP XX — volatilité", "seriesId": SERIE_VOL, "universeId": "fixture_actions"}])


def combine():
    ss = {"s1": {"color": "#2A78D6", "lineWidthPt": 2, "showMarkers": False, "chartType": None, "axis": "primary",
                 "dataLabels": {"show": True, "lastPointOnly": True, "position": "above"}},
          "s2": {"color": "#1BAF7A", "lineWidthPt": 2, "showMarkers": True, "chartType": "line", "axis": "secondary",
                 "dataLabels": {"content": "value", "format": fmt("percent", 2), "color": None}},
          "s3": {"color": "#D0D5DD", "lineWidthPt": 1, "showMarkers": False, "chartType": "area"}}
    st = chart_style("Encours et taux", ss,
                     axisY2={"show": True, "title": "Taux 10 ans", "min": 0, "max": 5, "format": fmt("percent", 1)},
                     dataLabels={"show": False, "position": "auto", "content": "value", "format": None, "fontSizePt": None,
                                 "color": None, "lastPointOnly": False})
    content = {"chartType": "column", "xKind": "date", "series": [
        {"seriesKey": "s1", "label": "Encours", "bindingId": "bnd-p2-c1", "cachedPoints": points([10, 11, 12, 12.5, 13, 14])},
        {"seriesKey": "s2", "label": "ZZTX10 XX", "bindingId": "bnd-p2-c2", "cachedPoints": points([3.1, 3.0, 2.9, 3.2, 3.3, 3.25])},
        {"seriesKey": "s3", "label": "Objectif", "bindingId": "bnd-p2-c3", "cachedPoints": points([9, 10, 11, 12, 13, 14])}]}
    return element("el-p2-combine", "chart", "Combiné", layout(0.05, 0.5, 0.6, 0.45), content, st,
                   bindings=[{"bindingId": "bnd-p2-c1", "role": "series", "label": "Encours", "seriesId": None, "universeId": None},
                             {"bindingId": "bnd-p2-c2", "role": "series", "label": "ZZTX10 XX", "seriesId": SERIE_TAUX, "universeId": "fixture_taux"},
                             {"bindingId": "bnd-p2-c3", "role": "series", "label": "Objectif", "seriesId": None, "universeId": None}])


def texte_vertical():
    """v1.4 (T05.6) : orientation du texte dans la zone, espacement des caractères et ombre, sur plusieurs paragraphes."""
    paras = [{"runs": [{"text": "Titre ", "style": {"bold": True, "shadow": True}},
                       {"text": "espacé", "style": {"letterSpacingPt": 2.5, "color": "#2A78D6"}},
                       {"text": " serré", "style": {"letterSpacingPt": -1.5, "shadow": False}}],
              "level": 0, "list": None, "align": "center"},
             {"runs": [{"text": "Point", "style": {"letterSpacingPt": None}}], "level": 0, "list": {"type": "bullet"}}]
    texte = LF.join("".join(r["text"] for r in p["runs"]) for p in paras)
    return element("el-p2-vertical", "text", "Texte vertical", layout(0.05, 0.35, 0.15, 0.6),
                   {"paragraphs": paras, "text": texte}, text_style(14, textDirection="rotate90"), origin="user-inserted")


def poc2_complet():
    s1 = [texte_riche(), texte_simple(), tableau_style()]
    s2 = [camembert("el-p2-pie", "pie", 0, [42.5, 37.0, 20.5]), camembert("el-p2-anneau", "doughnut", 0.5, [None, 0, None], linked=False),
          nuage(), combine()]
    s2[1]["layout"] = layout(0.7, 0.05, 0.25, 0.4)
    s3 = [element("el-p2-img-fichier", "image", "Logo", layout(0.05, 0.05, 0.2, 0.2),
                  {"src": IMG_FICHIER, "alt": "Logo fictif", "fileName": "logo.png"}, {"objectFit": "contain"}),
          element("el-p2-img-donnees", "image", "Pixel", layout(0.3, 0.05, 0.1, 0.1),
                  {"src": IMG_DONNEES, "alt": "Pixel", "fileName": "pixel.png"}, {"objectFit": "cover"}, origin="user-inserted"),
          element("el-p2-img-vide", "image", "Image absente", layout(0.45, 0.05, 0.1, 0.1),
                  {"src": None, "alt": "", "fileName": None}, {"objectFit": "contain"}),
          element("el-p2-forme", "shape", "Forme", layout(0.6, 0.05, 0.2, 0.2), {"shapeType": "ellipse"},
                  {"fill": "#dce6f5", "stroke": None, "strokeWidthPt": 1, "fillOpacity": 0.8}),
          texte_vertical()]
    slides = [{"slideId": "sld-p2-01", "name": "Textes et tableau", "background": "#FFFFFF", "elements": s1},
              {"slideId": "sld-p2-02", "name": "Graphiques", "background": "#F9FAFB", "elements": s2},
              {"slideId": "sld-p2-03", "name": None, "background": None, "elements": s3}]
    return projet("poc-2", "prj-fixture-poc2", "Fixture poc-2 complète", slides)


# ---------------------------------------------------------------------------------------------------------------
# poc2_invalides : chaque cas = poc2_complet + UNE modification ; refus attendu
# ---------------------------------------------------------------------------------------------------------------
def poc2_invalides(base):
    cas = []
    index = {e["elementId"]: (si, ei) for si, s in enumerate(base["slides"]) for ei, e in enumerate(s["elements"])}

    def el(eid):
        si, ei = index[eid]
        return copy.deepcopy(base["slides"][si]["elements"][ei])

    def add(nom, regle, fragment, eid=None, fn=None, slide=None, racine=None):
        c = {"nom": nom, "regle": regle, "fragmentNavigateur": fragment}
        if eid:
            e = el(eid)
            fn(e)
            c.update({"remplace": "element", "slideId": base["slides"][index[eid][0]]["slideId"], "valeur": e})
        elif slide is not None:
            s = copy.deepcopy(base["slides"][slide])
            fn(s)
            c.update({"remplace": "slide", "slideId": s["slideId"], "valeur": s})
        else:
            c.update({"remplace": "racine", "valeur": racine})
        cas.append(c)

    def set_(path, value):
        def fn(e):
            node = e
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = value
        return fn

    def delete(path):
        def fn(e):
            node = e
            for k in path[:-1]:
                node = node[k]
            del node[path[-1]]
        return fn

    def both(*fns):
        def fn(e):
            for f in fns:
                f(e)
        return fn

    P = ["content", "paragraphs"]
    # G1
    add("version poc-1 non migrée", "G1", "schemaVersion inattendue", racine={"schemaVersion": "poc-1"})
    # G3 / G8 / G9
    add("fond de slide nommé", "G3", "background : couleur #RRGGBB", slide=0, fn=set_(["background"], "red"))
    add("couleur de passage url()", "G3", "content.paragraphs[0].runs[0].style.color : couleur",
        "el-p2-riche", set_(P + [0, "runs", 0, "style", "color"], "url(https://exemple.invalid)"))
    add("couleur à 3 chiffres dans une bordure de cellule", "G3", "couleur #RRGGBB ou null attendue",
        "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "borders", "bottom", "color"], "#F00"))
    add("couleur numérique (feuille non chaîne)", "G3", "style.fill : couleur", "el-p2-forme", set_(["style", "fill"], 16711680))
    add("couleur hors style/content (clé d'élément)", "G3", "xColor : couleur", "el-p2-forme", set_(["xColor"], "blue"))
    add("image externe https", "G8", "content.src", "el-p2-img-fichier", set_(["content", "src"], "https://exemple.invalid/a.png"))
    add("image javascript:", "G8", "content.src", "el-p2-img-fichier", set_(["content", "src"], "javascript:alert(1)"))
    add("image Trame à nom non conforme", "G8", "content.src", "el-p2-img-fichier", set_(["content", "src"], "api/images/../secret.png"))
    add("image data: non image", "G8", "content.src", "el-p2-img-donnees", set_(["content", "src"], "data:text/html;base64,PGI+"))
    # G4
    add("liaison cell référencée par une série", "G4", "rôle « series » attendu",
        "el-p2-combine", set_(["bindings", 0, "role"], "cell"))
    add("liaison series référencée par une part", "G4", "rôle « cell » attendu", "el-p2-pie", set_(["bindings", 0, "role"], "series"))
    add("série X de rôle cell", "G4", "série X", "el-p2-nuage", set_(["bindings", 1, "role"], "cell"))
    # G6 / G5 texte
    add("texte sans paragraphs", "G6", "content.paragraphs obligatoire", "el-p2-simple", delete(P))
    add("paragraphs vide", "G6", "de 1 à 1000 paragraphes", "el-p2-simple", both(set_(P, []), set_(["content", "text"], "")))
    add("paragraphe sans runs", "G6", "passages attendus", "el-p2-simple", delete(P + [0, "runs"]))
    add("paragraphe sans level", "G6", "niveau hors bornes", "el-p2-simple", delete(P + [0, "level"]))
    add("paragraphe sans list", "G6", "list obligatoire", "el-p2-simple", delete(P + [0, "list"]))
    add("niveau 9", "G5", "niveau hors bornes", "el-p2-simple", set_(P + [0, "level"], 9))
    add("niveau décimal", "G5", "niveau hors bornes", "el-p2-simple", set_(P + [0, "level"], 1.5))
    add("clé inconnue de passage", "G5", "clé inconnue « weight »", "el-p2-riche", set_(P + [0, "runs", 0, "style", "weight"], "bold"))
    add("clé inconnue de paragraphe", "G5", "clé inconnue « bullet »", "el-p2-simple", set_(P + [0, "bullet"], True))
    # P11-16 : contrat de 1 à 4 000 pt ; 0,5 pt reste hors bornes
    add("taille de police 0,5 pt", "G5", "taille hors bornes", "el-p2-riche", set_(P + [0, "runs", 2, "style", "fontSizePt"], 0.5))
    add("police avec accolade", "G5", "police invalide", "el-p2-riche", set_(P + [0, "runs", 2, "style", "fontFamily"], "Arial}"))
    add("baseline inconnue", "G5", "super ou sub attendu", "el-p2-riche", set_(P + [0, "runs", 3, "style", "baseline"], "superscript"))
    add("booléen en chaîne", "G5", "booléen attendu", "el-p2-riche", set_(P + [0, "runs", 0, "style", "bold"], "true"))
    add("retour chariot dans un passage", "A2", "retour chariot interdit", "el-p2-simple",
        both(set_(P + [0, "runs", 0, "text"], "Titre" + CR + "simple"), set_(["content", "text"], "Titre" + CR + "simple" + LF + "deuxième ligne")))
    add("passage vide parmi plusieurs", "G5", "passage vide", "el-p2-simple",
        set_(P + [0, "runs"], [{"text": "Titre simple", "style": {}}, {"text": "", "style": {}}]))
    add("clé de numéro sur une puce", "G5", "clé inconnue « format »", "el-p2-riche", set_(P + [2, "list", "format"], "arabicPeriod"))
    add("clé de puce sur un numéro", "G5", "clé inconnue « char »", "el-p2-riche", set_(P + [5, "list", "char"], "•"))
    add("format de numérotation inconnu", "G5", "format de numérotation inconnu", "el-p2-riche", set_(P + [5, "list", "format"], "upperGreek"))
    add("type de liste inconnu", "G6", "list.type doit valoir bullet ou number", "el-p2-riche", set_(P + [2, "list", "type"], "check"))
    add("puce de deux caractères", "G5", "un seul caractère visible", "el-p2-riche", set_(P + [3, "list", "char"], "->"))
    add("start 0", "G5", "entier de 1 à 9999", "el-p2-riche", set_(P + [5, "list", "start"], 0))
    add("indent incomplet", "G5", "indent attendu", "el-p2-riche", set_(P + [1, "indent"], {"leftPt": 10}))
    add("interligne multiple 6", "G5", "lineSpacing attendu", "el-p2-riche", set_(P + [0, "lineSpacing", "value"], 6))
    add("alignement inconnu", "G5", "alignement inconnu", "el-p2-riche", set_(P + [0, "align"], "middle"))
    # v1.4 (T05.6) : espacement des caractères, ombre, orientation ; style de zone d'un texte contrôlé
    R = P + [0, "runs"]
    add("espacement des caractères 60 pt", "G5", "espacement des caractères hors bornes", "el-p2-vertical", set_(R + [1, "style", "letterSpacingPt"], 60))
    add("espacement des caractères -11 pt", "G5", "espacement des caractères hors bornes", "el-p2-vertical", set_(R + [2, "style", "letterSpacingPt"], -11))
    add("espacement des caractères en chaîne", "G5", "espacement des caractères hors bornes", "el-p2-vertical", set_(R + [1, "style", "letterSpacingPt"], "2"))
    add("ombre en chaîne", "G5", "booléen attendu", "el-p2-vertical", set_(R + [0, "style", "shadow"], "true"))
    add("ombre objet", "G5", "booléen attendu", "el-p2-vertical", set_(R + [0, "style", "shadow"], {"blurPt": 3}))
    add("orientation inconnue", "G5", "horizontal, rotate90, rotate270 ou stacked attendu", "el-p2-vertical", set_(["style", "textDirection"], "vertical"))
    add("orientation numérique", "G5", "horizontal, rotate90, rotate270 ou stacked attendu", "el-p2-simple", set_(["style", "textDirection"], 90))
    add("alignement de zone inconnu", "G5", "left, center, right ou justify attendu", "el-p2-simple", set_(["style", "align"], "middle"))
    add("ancrage de zone inconnu", "G5", "top, middle ou bottom attendu", "el-p2-simple", set_(["style", "verticalAlign"], "center"))
    add("taille de zone 4001 pt", "G5", "taille hors bornes", "el-p2-simple", set_(["style", "fontSizePt"], 4001))
    add("gras de zone en chaîne", "G5", "booléen attendu", "el-p2-simple", set_(["style", "bold"], "true"))
    add("police de zone avec accolade", "G5", "police invalide", "el-p2-simple", set_(["style", "fontFamily"], "Arial}"))
    add("content.text différent de la projection", "G7", "ne correspond pas aux paragraphes", "el-p2-simple",
        set_(["content", "text"], "Titre modifié" + LF + "deuxième ligne"))
    add("content.text absent", "G7", "content.text (projection des paragraphes) manquant", "el-p2-simple", delete(["content", "text"]))
    add("plus de 20 000 caractères", "G5", "plus de 20000 caractères", "el-p2-simple",
        both(set_(P + [0, "runs", 0, "text"], "x" * 20001), set_(["content", "text"], "x" * 20001 + LF + "deuxième ligne")))
    # tableaux
    add("cellStyles sur une ligne inexistante", "G6", "clé inconnue « r9 »", "el-p2-tab", set_(["style", "cellStyles", "r9"], {"c1": {"bold": True}}))
    add("cellStyles sur une colonne inexistante", "G6", "clé inconnue « c9 »", "el-p2-tab", set_(["style", "cellStyles", "r1", "c9"], {"bold": True}))
    add("rowStyles orphelin", "G6", "clé inconnue « r9 »", "el-p2-tab", set_(["style", "rowStyles", "r9"], {"bold": True}))
    add("headerCellStyles orphelin", "G6", "clé inconnue « c9 »", "el-p2-tab", set_(["style", "headerCellStyles"], {"c9": {"bold": True}}))
    add("clé inconnue de cellule", "G5", "clé inconnue « padding »", "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "padding"], 4))
    add("format de cellule inconnu", "G5", "kind invalide", "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "format"], fmt("ratio")))
    add("format de cellule à 7 décimales", "G5", "decimals entier de 0 à 6", "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "format"], fmt("number", 7)))
    add("format de cellule sans currency", "G5", "currency", "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "format"], {"kind": "number", "decimals": 2}))
    add("format sur un en-tête", "G5", "format non permis sur un en-tête", "el-p2-tab", set_(["style", "headerCellStyles"], {"c1": {"format": fmt("number", 2)}}))
    add("empilement inconnu", "G5", "stacking stacked, percent ou null", "el-p2-combine", set_(["style", "stacking"], "double"))   # v1.5 proposée (T05.26)
    add("empilement avec axe secondaire", "G5", "ni type par série ni axe secondaire", "el-p2-combine", set_(["style", "stacking"], "stacked"))
    add("empilement d'un nuage", "G5", "réservé à column, bar et area", "el-p2-nuage", set_(["style", "stacking"], "percent"))
    add("bordure de 7 pt", "G5", "widthPt de 0 à 6", "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "borders", "bottom", "widthPt"], 7))
    add("bordure sans color", "G5", "color obligatoire", "el-p2-tab", delete(["style", "cellStyles", "r1", "c2", "borders", "bottom", "color"]))
    add("tirets inconnus", "G5", "solid, dashed ou dotted", "el-p2-tab", set_(["style", "border", "dash"], "double"))
    add("inner inconnu", "G5", "none, horizontal ou all", "el-p2-tab", set_(["style", "border", "inner"], "vertical"))
    add("hauteur de ligne 2 pt", "G5", "de 4 à 400 pt", "el-p2-tab", set_(["style", "rowStyles", "r1", "heightPt"], 2))
    add("alignement vertical inconnu", "G5", "top, middle ou bottom", "el-p2-tab", set_(["style", "cellStyles", "r1", "c2", "verticalAlign"], "center"))
    add("fusions qui se chevauchent", "G6", "chevauche une autre fusion", "el-p2-tab",
        set_(["content", "merges"], [{"rowKey": "r2", "columnKey": "c1", "rowSpan": 2, "colSpan": 1},
                                     {"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]))
    add("cellule couverte reliée", "G6", "non vide ou reliée", "el-p2-tab",
        set_(["content", "merges"], [{"rowKey": "r1", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]))
    add("cellule couverte non vide", "G6", "non vide ou reliée", "el-p2-tab",
        set_(["content", "merges"], [{"rowKey": "r1", "columnKey": "c3", "rowSpan": 2, "colSpan": 1}]))
    add("fusion qui sort du tableau", "G6", "sort du tableau", "el-p2-tab",
        set_(["content", "merges"], [{"rowKey": "r3", "columnKey": "c3", "rowSpan": 2, "colSpan": 1}]))
    add("fusion 1×1", "G6", "l'un au moins > 1", "el-p2-tab",
        set_(["content", "merges"], [{"rowKey": "r3", "columnKey": "c3", "rowSpan": 1, "colSpan": 1}]))
    add("fusion d'origine inconnue", "G6", "cellule d'origine inconnue", "el-p2-tab",
        set_(["content", "merges"], [{"rowKey": "r9", "columnKey": "c1", "rowSpan": 2, "colSpan": 1}]))
    # graphiques
    add("type de graphique inconnu", "G5", "chartType inconnu", "el-p2-combine", set_(["content", "chartType"], "radar"))
    add("camembert avec séries", "G6", "ni series ni seriesStyles", "el-p2-pie",
        set_(["content", "series"], [{"seriesKey": "s1", "label": "x", "bindingId": None, "cachedPoints": []}]))
    add("13 parts", "G5", "de 1 à 12 parts", "el-p2-anneau",
        both(set_(["content", "slices"], [{"sliceKey": "p%d" % i, "label": "P%d" % i, "value": 1, "bindingId": None} for i in range(1, 14)]),
             set_(["style", "sliceStyles"], {"p%d" % i: {"color": "#2A78D6"} for i in range(1, 14)})))
    add("camembert sans parts", "G6", "parts attendues", "el-p2-anneau", both(set_(["content", "slices"], []), set_(["style", "sliceStyles"], {})))
    add("sliceStyles incomplet", "G6", "sliceStyles manquant pour p3", "el-p2-pie", delete(["style", "sliceStyles", "p3"]))
    add("sliceStyles orphelin", "G6", "sliceStyles orphelin p9", "el-p2-pie", set_(["style", "sliceStyles", "p9"], {"color": "#000000"}))
    add("couleur de part nulle", "A3", "couleur #RRGGBB obligatoire", "el-p2-pie", set_(["style", "sliceStyles", "p1", "color"], None))
    add("sliceKey dupliquée", "G6", "sliceKey dupliqué", "el-p2-anneau", set_(["content", "slices", 1, "sliceKey"], "p1"))
    add("valeur de part négative", "G5", "valeur positive ou nulle", "el-p2-anneau", set_(["content", "slices", 1, "value"], -1))
    add("trou sur un camembert", "G5", "0 pour un camembert", "el-p2-pie", set_(["style", "pie", "holeRatio"], 0.5))
    add("trou d'anneau 0,95", "G5", "de 0,1 à 0,9 pour un anneau", "el-p2-anneau", set_(["style", "pie", "holeRatio"], 0.95))
    add("angle 360", "G5", "entier de 0 à 359", "el-p2-pie", set_(["style", "pie", "startAngleDeg"], 360))
    add("slices sur une courbe", "G6", "content.slices réservé", "el-p2-combine", set_(["content", "slices"], []))
    add("scatter en xKind date", "G6", "scatter et xKind « number » vont ensemble", "el-p2-nuage", set_(["content", "xKind"], "date"))
    add("xKind number sur une courbe", "G6", "scatter et xKind « number » vont ensemble", "el-p2-combine", set_(["content", "xKind"], "number"))
    add("point XY à x texte", "G5", "x et y numériques attendus", "el-p2-nuage", set_(["content", "series", 0, "cachedPoints", 0, "x"], "12,4"))
    add("date de point XY invalide", "G5", "date AAAA-MM-JJ attendue", "el-p2-nuage", set_(["content", "series", 0, "cachedPoints", 0, "date"], "31/08/2026"))
    add("xSource hors nuage", "G6", "xSource réservé au nuage de points", "el-p2-combine",
        set_(["content", "series", 2, "xSource"], {"bindingId": None, "label": "X"}))
    add("axisX min ≥ max", "G5", "min doit être inférieur à max", "el-p2-nuage", set_(["style", "axisX", "min"], 30))
    add("marqueur de 25 pt", "G5", "de 1 à 20 pt", "el-p2-nuage", set_(["style", "seriesStyles", "s1", "markerSizePt"], 25))
    add("type de série bar", "G5", "column, line, area ou null", "el-p2-combine", set_(["style", "seriesStyles", "s1", "chartType"], "bar"))
    add("type par série sur un nuage", "G6", "type par série seulement si", "el-p2-nuage", set_(["style", "seriesStyles", "s1", "chartType"], "line"))
    add("série secondaire sans axisY2", "G6", "style.axisY2 obligatoire", "el-p2-combine", delete(["style", "axisY2"]))
    add("toutes les séries secondaires", "G6", "au moins une série doit rester", "el-p2-combine",
        both(set_(["style", "seriesStyles", "s1", "axis"], "secondary"), set_(["style", "seriesStyles", "s3", "axis"], "secondary")))
    add("axe inconnu", "G5", "axis primary ou secondary", "el-p2-combine", set_(["style", "seriesStyles", "s2", "axis"], "right"))
    add("axisY2 min ≥ max", "G5", "min doit être inférieur à max", "el-p2-combine", set_(["style", "axisY2", "min"], 5))
    add("axisY2 sans format", "G6", "format obligatoire", "el-p2-combine", delete(["style", "axisY2", "format"]))
    add("étiquettes en pourcentage sur un combiné", "G5", "percent et categoryPercent", "el-p2-combine",
        set_(["style", "dataLabels", "content"], "percent"))
    add("dataLabels global sans show", "G6", "show obligatoire", "el-p2-combine", delete(["style", "dataLabels", "show"]))
    add("position d'étiquette inconnue", "G5", "position inconnue", "el-p2-combine", set_(["style", "seriesStyles", "s1", "dataLabels", "position"], "left"))
    add("devise en minuscules", "G5", "code ISO 4217", "el-p2-combine", set_(["style", "axisY2", "format", "currency"], "eur"))
    # G2 (poc-1 maintenus) et robustesse
    add("liaison référencée deux fois", "G2", "référencée 2 fois", "el-p2-nuage", set_(["content", "series", 0, "xSource", "bindingId"], "bnd-p2-y"))
    add("seriesId sans universeId", "G2", "tous deux renseignés", "el-p2-tab", set_(["bindings", 0, "universeId"], None))
    add("liaison non objet", "G2", "liaison illisible", "el-p2-forme", set_(["bindings"], ["bnd-x"]))
    add("ligne de tableau non objet", "G2", "tableau illisible", "el-p2-tab", set_(["content", "rows", 2], None))
    add("seriesStyles manquant", "G2", "seriesStyles manquant pour s3", "el-p2-combine", delete(["style", "seriesStyles", "s3"]))
    return {"description": "Cas invalides : chaque cas = poc2_complet.json + UNE modification ; validation : REFUS attendu.",
            "base": "poc2_complet.json",
            "mode_d_emploi": ("remplace = element : l'élément de même elementId de la slide slideId est remplacé par valeur ; "
                              "slide : la slide de même slideId est remplacée ; racine : les clés de valeur remplacent celles du projet. "
                              "regle : identifiant de la règle du contrat (§ 9.2). fragmentNavigateur : sous-chaîne d'au moins un "
                              "message de contrats.js (informatif pour le serveur, qui doit refuser avec un message préfixé "
                              "slideId/elementId)."),
            "cas": cas}


def ecrire(dossier, nom, donnees):
    data = (json.dumps(donnees, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (dossier / nom).write_bytes(data)
    return len(data)


def main():
    p1 = poc1_complet()
    p2 = poc2_complet()
    fichiers = {"poc1_complet.json": p1, "poc1_complet.migre.json": migre_attendu(p1),
                "poc1_complet.rapport.json": rapport_attendu(), "poc1_refus.json": poc1_refus(),
                "poc2_complet.json": p2, "poc2_invalides.json": poc2_invalides(p2)}
    for d in sys.argv[1:]:
        dossier = Path(d)
        dossier.mkdir(parents=True, exist_ok=True)
        for nom, donnees in fichiers.items():
            print(dossier / nom, ecrire(dossier, nom, donnees))


if __name__ == "__main__":
    main()
