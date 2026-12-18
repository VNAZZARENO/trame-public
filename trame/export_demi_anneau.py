"""Export PowerPoint (P6-27 / P6-16) : demi-anneau TRAME → anneau PowerPoint NATIF à secteur masqué, dans le moteur
commun (même cadre, même légende, même titre, mêmes polices que les autres graphiques).

Reprise du prototype V2 (02/11) : secteur masqué EN PREMIER (indice 0, somme des parts par formule), départ à 90° ;
parts visibles de 9 h à 3 h par le haut ; pourcentages calculés sur les seules parts visibles par une plage de
cellules (c15:datalabelsRange, colonne C = B / total visible, recalculée par Excel). PowerPoint contraint la zone
de tracé au cadre : celui-ci conserve le haut et la largeur TRAME et se prolonge sous le dessin pour contenir
le cercle complet (limite signalée au contrôle préalable, restant soumise à arbitrage). Le demi-cercle visible
suit le Workspace (drawPie : r = min(l/2, h) × 0,92, centre = haut + (h + r) / 2).
"""
from __future__ import annotations

import io

import xlsxwriter
from lxml import etree
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml.ns import qn
from pptx.util import Emu

from . import export_formats as F
from .export_graphiques import (PALETTE, _cadre_graphique, _disposition, _e, _legende_titre, _ligne, _pied, _remplir, _txpr,
                                contraste, etiquettes, format_etiquette, geometrie)

C15 = "http://schemas.microsoft.com/office/drawing/2012/chart"
EXT_PLAGE = "{02D57815-91ED-43cb-92C2-25804820EDAC}"     # c15:datalabelsRange (série)
EXT_AFFICHE = "{CE6537A1-D6FC-4f65-9D91-7224C49458BB}"   # c15:showDataLabelsRange (étiquettes)
NNBSP = " "


def _classeur(noms, valeurs, decimales):
    """Feuille : ligne 2 = secteur masqué (=SOMME des parts) ; colonne C = part / total visible (étiquettes %)."""
    flux = io.BytesIO()
    wb = xlsxwriter.Workbook(flux, {"in_memory": True})
    ws = wb.add_worksheet("Feuil1")
    pct = wb.add_format({"num_format": "0" + ("." + "0" * decimales if decimales else "") + '"' + NNBSP + '"%'})
    n, total = len(noms), sum(v for v in valeurs if v is not None)
    ws.write_row(0, 0, ["", "Valeurs", "Étiquette %"])
    ws.write_string(1, 0, "")
    ws.write_formula(1, 1, f"=SUM(B3:B{n + 2})", None, total)
    for i, (nom, v) in enumerate(zip(noms, valeurs), start=2):
        ws.write_string(i, 0, nom)
        (ws.write_blank(i, 1, None) if v is None else ws.write_number(i, 1, v))
        ws.write_formula(i, 2, f'=IF(AND(ISNUMBER(B{i + 1}),$B$2<>0),B{i + 1}/$B$2,"")', pct, (v / total) if (v is not None and total) else "")
    ws.set_column(0, 0, 18)
    wb.close()
    return flux.getvalue()


def _texte_pourcent(x, decimales):
    return f"{x * 100:.{decimales}f}".replace(".", ",") + NNBSP + "%"


def ecrire(shapes, o, plan, sid, el, st, contenu, police, fs, W, H):
    parts = contenu.get("slices") or []
    noms = [p.get("label") or f"Part {i + 1}" for i, p in enumerate(parts)]
    valeurs = [p["value"] if isinstance(p.get("value"), (int, float)) and p["value"] >= 0 else None for p in parts]
    total = sum(v for v in valeurs if v is not None)
    pie = st.get("pie") if isinstance(st.get("pie"), dict) else {}
    dl = etiquettes(st, None)
    dl["lastPointOnly"] = False
    fmt = format_etiquette(dl.get("format"), None)
    dec = fmt["decimals"] if fmt["kind"] == "percent" else 0
    pourcent = dl["content"] in ("percent", "categoryPercent")
    donnees = CategoryChartData(number_format="General")
    donnees.categories = [""] + noms
    donnees.add_series("Valeurs", [total] + valeurs)
    x, y, cx, cy = o["cadre"]
    gf = shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Emu(x), Emu(y), Emu(cx), Emu(cy), donnees)
    g = gf.chart
    g.part.chart_workbook.update_from_xlsx_blob(_classeur(noms, valeurs, dec))
    pa = g._chartSpace.find(".//" + qn("c:plotArea"))
    pl = pa.find(qn("c:doughnutChart"))
    ser = pl.find(qn("c:ser"))
    for n in [n for n in ser if n.tag in (qn("c:spPr"), qn("c:dPt"), qn("c:dLbls"), qn("c:explosion"))]:
        ser.remove(n)
    tx = ser.find(qn("c:tx"))
    sp = etree.Element(qn("c:spPr"))
    _ligne(sp, "#FFFFFF", 1)
    tx.addnext(sp)
    prec = sp
    couleurs = []
    for k in range(len(parts) + 1):
        dpt = etree.Element(qn("c:dPt"))
        _e(dpt, "c:idx", k), _e(dpt, "c:bubble3D", 0)
        s2 = _e(dpt, "c:spPr")
        if k == 0:   # secteur masqué : ni fond ni trait
            _e(s2, "a:noFill")
            _ligne(s2)
        else:
            p = parts[k - 1]
            c = ((st.get("sliceStyles") or {}).get(p.get("sliceKey")) or {}).get("color") or PALETTE[(k - 1) % len(PALETTE)]
            couleurs.append(c)
            _remplir(s2, c)
            _ligne(s2, "#FFFFFF", 1, rond=True)
        prec.addnext(dpt)
        prec = dpt
    if dl["show"]:
        fsl = fs * 0.85
        taille = dl["fontSizePt"] or fsl * 0.95
        dls = etree.Element(qn("c:dLbls"))
        d0 = _e(dls, "c:dLbl")
        _e(d0, "c:idx", 0), _e(d0, "c:delete", 1)
        drapeaux = {"showLegendKey": 0, "showVal": 0 if pourcent or dl["content"] == "category" else 1,
                    "showCatName": 1 if dl["content"] in ("category", "categoryPercent") else 0, "showSerName": 0, "showPercent": 0,
                    "showBubbleSize": 0}
        for k, c in enumerate(couleurs, start=1):
            d = _e(dls, "c:dLbl")
            _e(d, "c:idx", k)
            _e(d, "c:numFmt", formatCode=F.format_excel(fmt), sourceLinked=0)
            s3 = _e(d, "c:spPr")
            _e(s3, "a:noFill")
            _ligne(s3)
            _txpr(d, taille, (dl["color"] or "#" + contraste(c)).lstrip("#"), police)
            for nom, v in drapeaux.items():
                _e(d, "c:" + nom, v)
            if dl["content"] == "categoryPercent":
                etree.SubElement(d, qn("c:separator")).text = " "
            if pourcent:
                ext = _e(_e(d, "c:extLst"), "c:ext", uri=EXT_AFFICHE)
                etree.SubElement(ext, f"{{{C15}}}showDataLabelsRange", nsmap={"c15": C15}).set("val", "1")
        _e(dls, "c:numFmt", formatCode=F.format_excel(fmt), sourceLinked=0)
        s4 = _e(dls, "c:spPr")
        _e(s4, "a:noFill")
        _ligne(s4)
        _txpr(dls, taille, "FFFFFF", police)
        for nom, v in drapeaux.items():
            _e(dls, "c:" + nom, v)
        if dl["content"] == "categoryPercent":
            etree.SubElement(dls, qn("c:separator")).text = " "
        if pourcent:
            ext = _e(_e(dls, "c:extLst"), "c:ext", uri=EXT_AFFICHE)
            etree.SubElement(ext, f"{{{C15}}}showDataLabelsRange", nsmap={"c15": C15}).set("val", "1")
        prec.addnext(dls)
        if pourcent:   # plage des étiquettes et son cache : pourcentages des seules parts visibles
            ext_lst = ser.find(qn("c:extLst"))
            if ext_lst is None:
                ext_lst = _e(ser, "c:extLst")
            e = _e(ext_lst, "c:ext", uri=EXT_PLAGE)
            plage = etree.SubElement(e, f"{{{C15}}}datalabelsRange", nsmap={"c15": C15})
            etree.SubElement(plage, f"{{{C15}}}f").text = f"Feuil1!$C$2:$C${len(parts) + 2}"
            cache = etree.SubElement(plage, f"{{{C15}}}dlblRangeCache")
            _e(cache, "c:ptCount", len(parts) + 1)
            for i, v in enumerate(valeurs, start=1):
                if v is not None and total:
                    pt = _e(cache, "c:pt", idx=i)
                    etree.SubElement(pt, qn("c:v")).text = _texte_pourcent(v / total, dec)
    # références du classeur : feuille « Feuil1 » écrite par le classeur ci-dessus
    for f in ser.iter(qn("c:f")):
        f.text = f.text.replace("Sheet1!", "Feuil1!")
    for tag in ("c:firstSliceAng", "c:holeSize"):
        n = pl.find(qn(tag))
        if n is not None:
            pl.remove(n)
    _e(pl, "c:firstSliceAng", 90)
    trou = pie.get("holeRatio") if isinstance(pie.get("holeRatio"), (int, float)) and pie["holeRatio"] > 0 else 0.5
    _e(pl, "c:holeSize", max(10, min(90, int(round(trou * 100)))))
    # géométrie du Workspace : demi-cercle supérieur dans le cadre TRAME, cercle complet débordant dessous
    box, leg = geometrie(st, noms, W, H)
    w, h = box["right"] - box["left"], box["bottom"] - box["top"]
    r = max(4.0, min(w / 2, h) * (0.72 if dl["show"] and dl["position"] == "outsideEnd" else 0.92))
    ccx, ccy = (box["left"] + box["right"]) / 2, box["top"] + (h + r) / 2
    # PowerPoint ramène la zone de tracé dans le cadre (mesuré le 03/11) : le cadre est prolongé vers le bas pour contenir
    # le cercle complet ; la moitié basse (secteur masqué) est transparente. Haut, largeur, titre, légende et demi-cercle
    # visible restent aux positions du Workspace.
    H2 = max(H, ccy + r + 1)
    if H2 > H:
        gf.height = Emu(int(round(H2 * 12700)))
        plan.signaler("info", "demi-anneau-cadre", f"Demi-anneau « {el.get('name')} » : cadre PowerPoint prolongé de {H2 - H:.0f} pt sous la "
                      "zone visible (moitié basse transparente, sélection plus haute que le dessin).", sid, el.get("elementId"))
    for n in pa.findall(qn("c:layout")):
        pa.remove(n)
    pa.insert(0, _disposition(pa, (ccx - r) / W, (ccy - r) / H2, 2 * r / W, 2 * r / H2, interieur=True))
    sp = pa.find(qn("c:spPr"))
    if sp is None:
        sp = _e(pa, "c:spPr")
    for n in list(sp):
        sp.remove(n)
    _e(sp, "a:noFill")
    _ligne(sp)
    _cadre_graphique(g, st, police, fs)
    _legende_titre(g, st, {"n": len(parts), "legende": leg, "caches": [0]} if parts else {}, police, fs, W, H2)
    _pied(g, "gap")
    plan.signaler("info", "demi-anneau", f"Demi-anneau « {el.get('name')} » : anneau PowerPoint natif à secteur masqué ; une part "
                  "ajoutée dans « Modifier les données » doit recopier la formule de pourcentage (colonne C).", sid, el.get("elementId"))
    return gf
