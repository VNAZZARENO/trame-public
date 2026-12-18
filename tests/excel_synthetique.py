"""P9-12 : classeurs Excel SYNTHÉTIQUES pour les tests (aucune donnée réelle, aucun fichier de production).

Écrits directement en SpreadsheetML (zipfile) pour maîtriser ce qu'un vrai classeur enregistré par Excel contient :
résultats de formules en cache (<v>), formules SANS résultat (<f> seul), erreurs (t="e"), textes d'attente Bloomberg,
dates (format date), pourcentages (format %), tableaux nommés (avec identifiants de colonnes), noms définis (locaux et
globaux) et graphiques DrawingML reliés aux cellules.

Cellule : ("n", valeur[, style]) | ("s", texte[, style]) | ("f", formule, résultat[, style]) | ("fnr", formule[, style])
          | ("e", "#N/A"[, style]) | ("ec", "#DIV/0!"[, style]) (erreur sans formule) | ("ill", "abc") (illisible) | ("b", True)
Styles : 0 Standard, 1 « 0.00% », 2 date « dd/mm/yyyy », 3 « #,##0.00 », 4 en-tête (gras blanc sur fond bleu), 5 gras.
"""
from __future__ import annotations

import re
import zipfile
from xml.sax.saxutils import escape

NS_S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PR = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"

STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{NS_S}"><numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>
<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
<font><b/><sz val="12"/><color theme="4"/><name val="Arial"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E79"/></patternFill></fill></fills>
<borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
<xf numFmtId="10" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"/>
<xf numFmtId="4" fontId="0" fillId="0" borderId="0" applyNumberFormat="1"><alignment horizontal="right"/></xf>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1"><alignment horizontal="center"/></xf>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" applyFont="1"/></cellXfs></styleSheet>"""

THEME = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="{NS_A}" name="Synthetique"><a:themeElements><a:clrScheme name="S">
<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>
<a:dk2><a:srgbClr val="44546A"/></a:dk2><a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>
<a:accent1><a:srgbClr val="4472C4"/></a:accent1><a:accent2><a:srgbClr val="ED7D31"/></a:accent2>
<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3><a:accent4><a:srgbClr val="FFC000"/></a:accent4>
<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5><a:accent6><a:srgbClr val="70AD47"/></a:accent6>
<a:hlink><a:srgbClr val="0563C1"/></a:hlink><a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>
<a:fontScheme name="S"><a:majorFont><a:latin typeface="Calibri Light"/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/></a:minorFont></a:fontScheme>
<a:fmtScheme name="S"><a:fillStyleLst/><a:lnStyleLst/><a:effectStyleLst/><a:bgFillStyleLst/></a:fmtScheme></a:themeElements></a:theme>"""


def _col(lettres):
    n = 0
    for ch in lettres:
        n = n * 26 + ord(ch) - 64
    return n


def _cellule_xml(ref, spec, chaines):
    genre = spec[0]
    if genre == "n":
        st = spec[2] if len(spec) > 2 else 0
        return f'<c r="{ref}" s="{st}"><v>{repr(float(spec[1]))}</v></c>'
    if genre == "s":
        st = spec[2] if len(spec) > 2 else 0
        if spec[1] not in chaines:
            chaines.append(spec[1])
        return f'<c r="{ref}" s="{st}" t="s"><v>{chaines.index(spec[1])}</v></c>'
    if genre == "f":
        st = spec[3] if len(spec) > 3 else 0
        res = spec[2]
        if isinstance(res, str):
            return f'<c r="{ref}" s="{st}" t="str"><f>{escape(spec[1])}</f><v>{escape(res)}</v></c>'
        return f'<c r="{ref}" s="{st}"><f>{escape(spec[1])}</f><v>{repr(float(res))}</v></c>'
    if genre == "fnr":
        st = spec[2] if len(spec) > 2 else 0
        return f'<c r="{ref}" s="{st}"><f>{escape(spec[1])}</f></c>'
    if genre == "e":
        st = spec[2] if len(spec) > 2 else 0
        return f'<c r="{ref}" s="{st}" t="e"><f>NA()</f><v>{escape(spec[1])}</v></c>'
    if genre == "ec":   # P12-28 : erreur typée SANS formule (constante d'erreur)
        st = spec[2] if len(spec) > 2 else 0
        return f'<c r="{ref}" s="{st}" t="e"><v>{escape(spec[1])}</v></c>'
    if genre == "ill":   # P12-28 : valeur numérique illisible (texte non numérique dans <v> sans type)
        return f'<c r="{ref}"><v>{escape(spec[1])}</v></c>'
    if genre == "b":
        return f'<c r="{ref}" t="b"><v>{1 if spec[1] else 0}</v></c>'
    raise ValueError(genre)


def _feuille_xml(f, chaines, rid_dessin, rids_tables):
    lignes = {}
    for ref, spec in f.get("cells", {}).items():
        m = re.fullmatch(r"([A-Z]+)(\d+)", ref)
        lignes.setdefault(int(m.group(2)), []).append((_col(m.group(1)), ref, spec))
    cols = "".join(f'<col min="{a}" max="{b}" width="{w}" customWidth="1"/>' for a, b, w in f.get("cols", []))
    corps = []
    for r in sorted(lignes):
        ht = f.get("heights", {}).get(r)
        attr = f' ht="{ht}" customHeight="1"' if ht else ""
        cellules = "".join(_cellule_xml(ref, spec, chaines) for _, ref, spec in sorted(lignes[r]))
        corps.append(f'<row r="{r}"{attr}>{cellules}</row>')
    dessin = f'<drawing r:id="{rid_dessin}"/>' if rid_dessin else ""
    tables = (f'<tableParts count="{len(rids_tables)}">' + "".join(f'<tablePart r:id="{r}"/>' for r in rids_tables)
              + "</tableParts>") if rids_tables else ""
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{NS_S}" xmlns:r="{NS_R}">'
            f'<sheetFormatPr defaultRowHeight="15"/>' + (f"<cols>{cols}</cols>" if cols else "")
            + f'<sheetData>{"".join(corps)}</sheetData>{dessin}{tables}</worksheet>')


def _table_xml(n, t):
    entete = t.get("header", 1)
    cols = "".join(f'<tableColumn id="{cid}" name="{escape(nom)}"/>' for cid, nom in t["columns"])
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><table xmlns="{NS_S}" id="{n}" name="{escape(t["name"])}" '
            f'displayName="{escape(t["name"])}" ref="{t["ref"]}" headerRowCount="{entete}" totalsRowCount="{t.get("totals", 0)}">'
            f'<tableColumns count="{len(t["columns"])}">{cols}</tableColumns>'
            '<tableStyleInfo name="TableStyleMedium2" showRowStripes="1"/></table>')


def _serie_xml(i, s, genre):
    nom = f'<c:tx><c:strRef><c:f>{escape(s["name_ref"])}</c:f></c:strRef></c:tx>' if s.get("name_ref") else \
        (f'<c:tx><c:v>{escape(s["name"])}</c:v></c:tx>' if s.get("name") else "")
    couleur = ""
    if s.get("color"):
        plein = f'<a:solidFill><a:srgbClr val="{s["color"]}"/></a:solidFill>'
        couleur = f'<c:spPr><a:ln>{plein}</a:ln></c:spPr>' if genre in ("line", "scatter") else f"<c:spPr>{plein}</c:spPr>"
    if genre == "scatter":
        donnees = (f'<c:xVal><c:numRef><c:f>{escape(s["cat_ref"])}</c:f></c:numRef></c:xVal>'
                   f'<c:yVal><c:numRef><c:f>{escape(s["val_ref"])}</c:f></c:numRef></c:yVal>')
    else:
        cat = f'<c:cat><c:strRef><c:f>{escape(s["cat_ref"])}</c:f></c:strRef></c:cat>' if s.get("cat_ref") else ""
        donnees = cat + (f'<c:val>{s["val_xml"]}</c:val>' if s.get("val_xml") else f'<c:val><c:numRef><c:f>{escape(s["val_ref"])}</c:f></c:numRef></c:val>')
    marqueur = '<c:marker><c:symbol val="none"/></c:marker>' if genre == "line" else ""
    dpts = "".join(f'<c:dPt><c:idx val="{k}"/><c:spPr><a:solidFill><a:srgbClr val="{v}"/></a:solidFill></c:spPr></c:dPt>'
                   for k, v in (s.get("points_colors") or {}).items())
    return f'<c:ser><c:idx val="{s.get("idx", i)}"/><c:order val="{i}"/>{nom}{couleur}{marqueur}{dpts}{donnees}</c:ser>'


def graphique_xml(g):
    genre = g["type"]
    traces, axes = [], []
    groupes = g.get("plots") or [{"type": genre, "series": g["series"], "secondary": False}]
    for n, p in enumerate(groupes):
        t = p["type"]
        ids = ("1001", "1002") if not p.get("secondary") else ("2001", "2002")
        series = "".join(_serie_xml(i, s, t) for i, s in enumerate(p["series"]))
        if t in ("pie", "doughnut"):
            balise = "pieChart" if t == "pie" else "doughnutChart"
            extra = '<c:holeSize val="50"/>' if t == "doughnut" else ""
            etiq = '<c:dLbls><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="1"/></c:dLbls>' if g.get("labels") else ""
            traces.append(f'<c:{balise}><c:varyColors val="1"/>{series}{etiq}<c:firstSliceAng val="0"/>{extra}</c:{balise}>')
            continue
        if t in ("column", "bar"):
            corps = (f'<c:barChart><c:barDir val="{"bar" if t == "bar" else "col"}"/><c:grouping val="{g.get("grouping", "clustered")}"/>'
                     f'<c:varyColors val="0"/>{series}<c:axId val="{ids[0]}"/><c:axId val="{ids[1]}"/></c:barChart>')
        elif t == "scatter":
            corps = f'<c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>{series}<c:axId val="{ids[0]}"/><c:axId val="{ids[1]}"/></c:scatterChart>'
        elif t in ("line", "area"):
            balise = "lineChart" if t == "line" else "areaChart"
            corps = f'<c:{balise}><c:grouping val="standard"/><c:varyColors val="0"/>{series}<c:axId val="{ids[0]}"/><c:axId val="{ids[1]}"/></c:{balise}>'
        else:   # type non pris en charge (radar, 3D...) : balise brute
            corps = f'<c:{t}>{series}<c:axId val="{ids[0]}"/><c:axId val="{ids[1]}"/></c:{t}>'
        traces.append(corps)
        num = f'<c:numFmt formatCode="{g["axis_format"]}" sourceLinked="0"/>' if g.get("axis_format") else '<c:numFmt formatCode="General" sourceLinked="1"/>'
        echelle = "".join(f'<c:{k} val="{v}"/>' for k, v in (("max", g.get("max")), ("min", g.get("min"))) if v is not None)
        cat = "valAx" if t == "scatter" else ("dateAx" if g.get("date_axis") else "catAx")
        pos = "r" if p.get("secondary") else "l"
        axes.append(f'<c:{cat}><c:axId val="{ids[0]}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="{1 if p.get("secondary") else 0}"/>'
                    f'<c:axPos val="b"/><c:crossAx val="{ids[1]}"/></c:{cat}>'
                    f'<c:valAx><c:axId val="{ids[1]}"/><c:scaling><c:orientation val="minMax"/>{echelle}</c:scaling><c:delete val="0"/>'
                    f'<c:axPos val="{pos}"/>' + ('<c:majorGridlines/>' if n == 0 else "") + f'{num}<c:crossAx val="{ids[0]}"/></c:valAx>')
    titre = (f'<c:title><c:tx><c:rich><a:bodyPr/><a:p><a:r><a:t>{escape(g["title"])}</a:t></a:r></a:p></c:rich></c:tx></c:title>'
             '<c:autoTitleDeleted val="0"/>') if g.get("title") else '<c:autoTitleDeleted val="1"/>'
    legende = '<c:legend><c:legendPos val="b"/></c:legend>' if g.get("legend", True) else ""
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><c:chartSpace xmlns:c="{NS_C}" xmlns:a="{NS_A}" xmlns:r="{NS_R}">'
            f'<c:chart>{titre}<c:plotArea><c:layout/>{"".join(traces)}{"".join(axes)}</c:plotArea>{legende}<c:plotVisOnly val="1"/></c:chart>'
            '<c:txPr><a:bodyPr/><a:p><a:pPr><a:defRPr sz="1000"/></a:pPr></a:p></c:txPr></c:chartSpace>')


def ecrire_classeur(chemin, feuilles, noms=(), recalcul=False, date1904=False, xlsm=False, extra=None):
    """Écrit un classeur ; `noms` : [(nom, texte, feuille locale ou None, caché)] ; `extra` : {partie: octets}."""
    chaines, parties, types = [], {}, []
    rels_wb = []
    tables_n = graphe_n = dessin_n = 0
    for i, f in enumerate(feuilles, start=1):
        rels_f, rids_tables, rid_dessin = [], [], None
        for t in f.get("tables", []):
            tables_n += 1
            parties[f"xl/tables/table{tables_n}.xml"] = _table_xml(tables_n, t)
            types.append((f"/xl/tables/table{tables_n}.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.table+xml"))
            rid = f"rIdT{tables_n}"
            rels_f.append((rid, "table", f"../tables/table{tables_n}.xml"))
            rids_tables.append(rid)
        if f.get("charts"):
            dessin_n += 1
            ancres, rels_d = [], []
            for k, g in enumerate(f["charts"], start=1):
                graphe_n += 1
                parties[f"xl/charts/chart{graphe_n}.xml"] = g["xml"] if "xml" in g else graphique_xml(g)
                types.append((f"/xl/charts/chart{graphe_n}.xml", "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"))
                rels_d.append((f"rIdC{k}", "chart", f"../charts/chart{graphe_n}.xml"))
                ancres.append(f'<xdr:twoCellAnchor><xdr:from><xdr:col>6</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{k * 18}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
                              f'<xdr:to><xdr:col>14</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{k * 18 + 15}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>'
                              f'<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="{k + 1}" name="{escape(g["name"])}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>'
                              '<xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
                              f'<a:graphic><a:graphicData uri="{NS_C}"><c:chart xmlns:c="{NS_C}" r:id="rIdC{k}"/></a:graphicData></a:graphic>'
                              '</xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>')
            parties[f"xl/drawings/drawing{dessin_n}.xml"] = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><xdr:wsDr xmlns:xdr="{NS_XDR}" xmlns:a="{NS_A}" xmlns:r="{NS_R}">'
                                                             + "".join(ancres) + "</xdr:wsDr>")
            parties[f"xl/drawings/_rels/drawing{dessin_n}.xml.rels"] = _rels(rels_d)
            types.append((f"/xl/drawings/drawing{dessin_n}.xml", "application/vnd.openxmlformats-officedocument.drawing+xml"))
            rid_dessin = "rIdD1"
            rels_f.append((rid_dessin, "drawing", f"../drawings/drawing{dessin_n}.xml"))
        parties[f"xl/worksheets/sheet{i}.xml"] = _feuille_xml(f, chaines, rid_dessin, rids_tables)
        types.append((f"/xl/worksheets/sheet{i}.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"))
        if rels_f:
            parties[f"xl/worksheets/_rels/sheet{i}.xml.rels"] = _rels(rels_f)
        rels_wb.append((f"rId{i}", "worksheet", f"worksheets/sheet{i}.xml"))
    n = len(feuilles)
    rels_wb += [(f"rId{n + 1}", "styles", "styles.xml"), (f"rId{n + 2}", "theme", "theme/theme1.xml"),
                (f"rId{n + 3}", "sharedStrings", "sharedStrings.xml")]
    noms_xml = "".join(f'<definedName name="{escape(nm)}"' + (f' localSheetId="{[f["name"] for f in feuilles].index(loc)}"' if loc else "")
                       + (' hidden="1"' if cache else "") + f">{escape(txt)}</definedName>" for nm, txt, loc, cache in noms)
    calc = '<calcPr calcId="191029" fullCalcOnLoad="1"/>' if recalcul else '<calcPr calcId="191029"/>'
    parties["xl/workbook.xml"] = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{NS_S}" xmlns:r="{NS_R}">'
                                  + ('<workbookPr date1904="1"/>' if date1904 else "<workbookPr/>")
                                  + "<sheets>" + "".join(f'<sheet name="{escape(f["name"])}" sheetId="{i}" r:id="rId{i}"/>' for i, f in enumerate(feuilles, start=1))
                                  + "</sheets>" + (f"<definedNames>{noms_xml}</definedNames>" if noms_xml else "") + calc + "</workbook>")
    parties["xl/_rels/workbook.xml.rels"] = _rels(rels_wb)
    parties["xl/styles.xml"] = STYLES
    parties["xl/theme/theme1.xml"] = THEME
    parties["xl/sharedStrings.xml"] = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><sst xmlns="{NS_S}" count="{len(chaines)}" uniqueCount="{len(chaines)}">'
                                       + "".join(f"<si><t xml:space=\"preserve\">{escape(c)}</t></si>" for c in chaines) + "</sst>")
    principal = "application/vnd.ms-excel.sheet.macroEnabled.main+xml" if xlsm else \
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
    types += [("/xl/workbook.xml", principal), ("/xl/styles.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"),
              ("/xl/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
              ("/xl/sharedStrings.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml")]
    parties["[Content_Types].xml"] = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                      '<Default Extension="xml" ContentType="application/xml"/>'
                                      + "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in types) + "</Types>")
    parties["_rels/.rels"] = _rels([("rId1", "officeDocument", "xl/workbook.xml")])
    if xlsm:
        parties["xl/vbaProject.bin"] = b"FAUX PROJET VBA SYNTHETIQUE : jamais execute"
    for k, v in (extra or {}).items():
        parties[k] = v
    with zipfile.ZipFile(chemin, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in parties.items():
            z.writestr(nom, contenu)
    return chemin


def _rels(liste):
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{NS_PR}">'
            + "".join(f'<Relationship Id="{i}" Type="{RT}{t}" Target="{c}"/>' for i, t, c in liste) + "</Relationships>")


# -- classeur de référence de la recette ---------------------------------------------------------------------------

def reporting(chemin, version=1, erreur=False, **options):
    """« Reporting_Synthetique » : feuille Performances (tableau nommé Tableau_Perf, nom défini Plage_Perf, graphique
    Graphique_Perf à 2 séries), feuille Allocation (camembert), feuille Erreurs. `version` 2 : valeurs modifiées, 3 lignes
    et 2 colonnes ajoutées, une série ajoutée ; version 3 : lignes réordonnées et une ligne supprimée. `erreur` : la
    cellule C3 de Tableau_Perf devient « #N/A Requesting Data... » (attente Bloomberg simulée)."""
    fonds = ["Fonds A", "Fonds B", "Fonds C", "Fonds D"]
    perf = {"Fonds A": (0.0125, 0.034, 0.0812), "Fonds B": (0.0062, 0.0185, 0.0493),
            "Fonds C": (-0.0018, 0.0122, 0.0214), "Fonds D": (0.0083, 0.027, 0.0763)}
    colonnes = [(1, "Fonds"), (2, "1M"), (3, "3M"), (4, "YTD")]
    if version == 2:
        perf["Fonds A"] = (0.0131, 0.034, 0.0820)
        fonds += ["Fonds E", "Fonds F", "Fonds G"]
        perf.update({"Fonds E": (0.001, 0.002, 0.003), "Fonds F": (0.004, 0.005, 0.006), "Fonds G": (0.007, 0.008, 0.009)})
        colonnes += [(5, "1A"), (6, "3A")]
    if version == 3:
        fonds = ["Fonds C", "Fonds A", "Fonds D"]
    cellules = {}
    for k, (cid, nom) in enumerate(colonnes):
        cellules[f"{'ABCDEF'[k]}1"] = ("s", nom, 4)
    for r, nom in enumerate(fonds, start=2):
        cellules[f"A{r}"] = ("s", nom, 5)
        for k, v in enumerate(perf[nom]):
            cellules[f"{'BCD'[k]}{r}"] = ("f", f"RAND()*0+{v}", v, 1) if k == 2 else ("n", v, 1)
        for k in range(len(colonnes) - 4):
            cellules[f"{'EF'[k]}{r}"] = ("n", 0.01 * (r + k), 1)
    if erreur:
        cellules["C3"] = ("f", 'BDP("FONDS B","PERF_3M")', "#N/A Requesting Data...")
    fin = len(fonds) + 1
    der = "ABCDEF"[len(colonnes) - 1]
    # série chronologique pour le graphique (dates mensuelles)
    dates = [45291 + 31 * i for i in range(6)]   # janvier à juin 2024 (séries Excel)
    for i, d in enumerate(dates):
        cellules[f"H{i + 2}"] = ("n", d, 2)
        cellules[f"I{i + 2}"] = ("n", 100 + i * (2 if version == 1 else 3), 3)
        cellules[f"J{i + 2}"] = ("n", 100 + i * 1.5, 3)
        if version == 2:
            cellules[f"K{i + 2}"] = ("n", 99 + i, 3)
    cellules["H1"], cellules["I1"], cellules["J1"] = ("s", "Date"), ("s", "Fonds A"), ("s", "Benchmark")
    series = [{"name_ref": "Performances!$I$1", "cat_ref": "Performances!$H$2:$H$7", "val_ref": "Performances!$I$2:$I$7", "color": "1F4E79"},
              {"name_ref": "Performances!$J$1", "cat_ref": "Performances!$H$2:$H$7", "val_ref": "Performances!$J$2:$J$7", "color": "028282"}]
    if version == 2:
        cellules["K1"] = ("s", "Indice")
        series.append({"name_ref": "Performances!$K$1", "cat_ref": "Performances!$H$2:$H$7", "val_ref": "Performances!$K$2:$K$7", "color": "C00000"})
    perf_f = {"name": "Performances", "cells": cellules, "cols": [(1, 1, 16), (2, 6, 10)], "heights": {1: 20},
              "tables": [{"name": "Tableau_Perf", "ref": f"A1:{der}{fin}", "columns": colonnes}],
              "charts": [{"name": "Graphique_Perf", "type": "line", "title": "Performance cumulée", "series": series}]}
    alloc = {"Actions": 0.45, "Obligations": 0.35, "Monétaire": 0.20}
    if version == 2:
        alloc = {"Actions": 0.50, "Obligations": 0.30, "Monétaire": 0.20}
    cel_a = {"A1": ("s", "Classe"), "B1": ("s", "Poids")}
    for r, (k, v) in enumerate(alloc.items(), start=2):
        cel_a[f"A{r}"], cel_a[f"B{r}"] = ("s", k), ("n", v, 1)
    alloc_f = {"name": "Allocation", "cells": cel_a,
               "charts": [{"name": "Graphique_Alloc", "type": "pie", "title": "Allocation", "labels": True,
                           "series": [{"name_ref": "Allocation!$B$1", "cat_ref": "Allocation!$A$2:$A$4", "val_ref": "Allocation!$B$2:$B$4"}]}]}
    err = {"A1": ("s", "Libellé"), "B1": ("s", "Valeur"), "A2": ("s", "OK"), "B2": ("n", 1.5),
           "A3": ("s", "Erreur"), "B3": ("e", "#N/A"), "A4": ("s", "Bloomberg"), "B4": ("f", 'BDP("X","PX_LAST")', "#N/A Requesting Data..."),
           "A5": ("s", "Non calculé"), "B5": ("fnr", "B2*2"), "A6": ("s", "Vide")}
    err_f = {"name": "Erreurs", "cells": err, "tables": [{"name": "Tableau_Erreurs", "ref": "A1:B6", "columns": [(1, "Libellé"), (2, "Valeur")]}]}
    noms = [("Plage_Perf", f"Performances!$A$1:$D${fin}", None, False),
            ("Plage_Locale", "Performances!$A$1:$B$3", "Performances", False),
            ("Nom_Dynamique", "OFFSET(Performances!$A$1,0,0,5,4)", None, False),
            ("Nom_Externe", "[1]Feuil1!$A$1:$B$2", None, False),
            ("Nom_Discontinu", "Performances!$A$1:$A$3,Performances!$C$1:$C$3", None, False),
            ("Nom_Cache", "Performances!$A$1:$B$2", None, True)]
    return ecrire_classeur(chemin, [perf_f, alloc_f, err_f], noms=noms, **options)
