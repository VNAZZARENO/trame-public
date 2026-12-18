"""P12-12 : contrat de `tableLink` (graphique relié à un tableau TRAME) — miroir STRICT de
static/js/atelier/table-chart-link.js › validateLink et de contrats.js › validateTableLink.
Clé facultative d'un élément « chart » : absente = graphique inchangé. Adressage par identités (rowKey / columnKey /
elementId), jamais par adresse. Les valeurs matérialisées restent dans content.series[].cachedPoints (export inchangé).
Évolution du contrat POC-2 SOUMISE à la validation."""
from __future__ import annotations

import re

VERSION = 1
ENTETE = "@header"
_CLE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_AUTORISEES = {"version", "tableElementId", "cells", "orientation", "headers", "headerKey", "axisKey",
               "seriesOff", "names", "kinds", "keys", "status", "labels", "autoKinds", "autoFormat"}


def _cle_ou_entete(v) -> bool:
    return isinstance(v, str) and (v == ENTETE or bool(_CLE.fullmatch(v)))


def erreurs_lien_tableau(el: dict, err) -> None:
    """`err(message)` pour chaque défaut ; même règles que la validation JavaScript."""
    lien = el.get("tableLink")
    if el.get("kind") != "chart":
        err("tableLink : réservé aux graphiques.")
        return
    if el.get("excelLink") is not None:
        err("tableLink : un objet relié à Excel ne peut pas aussi être relié à un tableau (une seule source d'automatisation).")
    if not isinstance(lien, dict):
        err("tableLink : objet attendu.")
        return
    for k in sorted(set(lien) - _AUTORISEES):
        err(f"tableLink : clé inconnue « {k} ».")
    version = lien.get("version")
    if isinstance(version, bool) or version != VERSION:   # True == 1 en Python : refusé comme en JavaScript
        err(f"tableLink : version {VERSION} attendue.")
    if not (isinstance(lien.get("tableElementId"), str) and lien["tableElementId"]):
        err("tableLink : tableElementId attendu.")
    if lien.get("orientation") not in ("columns", "rows"):
        err("tableLink : orientation columns ou rows attendue.")
    if not isinstance(lien.get("headers"), bool):
        err("tableLink : headers booléen attendu.")
    for nom in ("headerKey", "axisKey"):
        v = lien.get(nom)
        if not (v is None or _cle_ou_entete(v)):
            err(f"tableLink : {nom} invalide.")
    cells = lien.get("cells")
    if not isinstance(cells, dict) or not cells:
        err("tableLink : cells : au moins une cellule attendue.")
    else:
        for rk, cols in cells.items():
            if not (_cle_ou_entete(rk) and isinstance(cols, list) and cols and all(isinstance(c, str) and _CLE.fullmatch(c) for c in cols)):
                err("tableLink : cells : rowKey → liste de columnKey attendu.")
            elif len(set(cols)) != len(cols):
                err("tableLink : cells : columnKey en double.")
    off = lien.get("seriesOff")
    if not (isinstance(off, list) and all(isinstance(k, str) for k in off) and len(set(off)) == len(off)):
        err("tableLink : seriesOff : liste sans doublon attendue.")
    noms = lien.get("names")
    if not (isinstance(noms, dict) and all(isinstance(v, str) and len(v) <= 120 for v in noms.values())):
        err("tableLink : names : textes de 120 caractères au plus attendus.")
    types = lien.get("kinds")
    if not (isinstance(types, dict) and all(v in ("column", "line", "area") for v in types.values())):
        err("tableLink : kinds : column, line ou area attendu.")
    cles = lien.get("keys")
    if not (isinstance(cles, dict) and all(isinstance(v, str) and re.fullmatch(r"[sp][0-9]+", v) for v in cles.values())):
        err("tableLink : keys : identités de séries (s1, s2…) attendues.")
    elif len(set(cles.values())) != len(cles):
        err("tableLink : keys : identités de séries en double.")
    for nom in ("labels", "autoKinds", "autoFormat"):
        if nom in lien and not isinstance(lien[nom], dict):
            err(f"tableLink : {nom} : objet attendu.")
    # exclusivité des sources : aucune série DataLoader sur un graphique relié à un tableau
    liaisons = {b.get("bindingId"): b for b in (el.get("bindings") or []) if isinstance(b, dict)}
    for s in (el.get("content") or {}).get("series", []) or []:
        b = liaisons.get(s.get("bindingId")) if isinstance(s, dict) else None
        if b and b.get("seriesId"):
            err("tableLink : une série reliée au catalogue DataLoader ne peut pas coexister avec une liaison à un tableau.")


# --- garde anti-fabrication (Assistant / API) : VÉRIFICATEUR, jamais un second moteur ----------------------------------
def _texte(v) -> str:
    """table-chart-link.js › labelText."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(int(v) if float(v).is_integer() else v).replace(".", ",")
    return str(v).strip()


def _nombre_lu(cellule):
    """Valeur réelle d'une cellule, None si vide, non numérique, en erreur ou périmée."""
    if not isinstance(cellule, dict) or (cellule.get("formula") and cellule["formula"].get("state") != "valid"):
        return None
    v = cellule.get("value")
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) <= 1e100 else None


def _meme(a, b) -> bool:
    if a is None or b is None or isinstance(a, bool) or isinstance(b, bool):
        return a is None and b is None
    return type(a) in (int, float, str) and a == b


def ecarts_valeurs(graphique: dict, tableau: dict | None) -> list[str]:
    """Chaque valeur du graphique relié doit être EXACTEMENT celle de la cellule référencée du tableau (même identité,
    même ordre, même abscisse) ; indisponible = aucune valeur. Liste vide : rien n'a été inventé."""
    lien, c = graphique.get("tableLink") or {}, graphique.get("content") or {}
    series, parts = c.get("series") or [], c.get("slices") or []
    sans_valeur = all(not s.get("cachedPoints") for s in series) and all(p.get("value") is None for p in parts)
    if (lien.get("status") or {}).get("error") or tableau is None:
        return [] if sans_valeur else ["valeurs présentes sur un graphique dont la source est indisponible"]
    contenu, style = tableau.get("content") or {}, tableau.get("style") or {}
    colonnes = [x.get("columnKey") for x in contenu.get("columns") or []]
    lignes = [(r.get("rowKey"), r.get("cells") or {}) for r in contenu.get("rows") or []]
    if style.get("showHeader") is not False:
        lignes.insert(0, (ENTETE, {x.get("columnKey"): {"value": x.get("header")} for x in contenu.get("columns") or []}))
    cellules = dict(lignes)
    sel = {(r, k) for r, cols in (lien.get("cells") or {}).items() for k in cols if r in cellules and k in colonnes}
    par_colonnes = lien.get("orientation") == "columns"
    rs = [r for r, _ in lignes if any(x == r for x, _ in sel)]
    cs = [k for k in colonnes if any(x == k for _, x in sel)]
    dims, obs = (cs, rs) if par_colonnes else ([r for r in rs if r != ENTETE], cs)
    cle = (lambda d, o: (o, d)) if par_colonnes else (lambda d, o: (d, o))
    cellule = lambda d, o: cellules[cle(d, o)[0]].get(cle(d, o)[1]) if cle(d, o) in sel else None   # noqa: E731
    tete = None
    if lien.get("headers"):
        voulu = lien.get("headerKey")
        tete = (obs[0] if obs else None) if voulu is None else (voulu if voulu in obs else None)
        if not par_colonnes and tete == ENTETE:
            tete = None
        obs = [o for o in obs if o != tete]
    axe, mode = lien.get("axisKey"), "number" if c.get("chartType") == "scatter" else c.get("xKind")

    def abscisse(i, o):
        if axe is None:
            return i + 1 if mode == "number" else str(i + 1)
        x = cellule(axe, o)
        if mode == "number":
            return _nombre_lu(x)
        if not isinstance(x, dict) or (x.get("formula") and x["formula"].get("state") != "valid"):
            return None
        return x.get("value") if mode == "date" else _texte(x.get("value"))

    xs, par_cle, pb = [abscisse(i, o) for i, o in enumerate(obs)], {v: k for k, v in (lien.get("keys") or {}).items()}, []
    noms, eteintes = lien.get("names") or {}, set(lien.get("seriesOff") or [])
    donnees = [d for d in dims if d != axe and any(cle(d, o) in sel for o in obs)]
    for s in series:
        d = par_cle.get(s.get("seriesKey"))
        points = s.get("cachedPoints") or []
        if d not in donnees or d in eteintes:
            if points:
                pb.append(f"série {s.get('seriesKey')} : valeurs sans source dans la sélection du tableau")
            continue
        attendu = [(xs[i], _nombre_lu(cellule(d, o))) for i, o in enumerate(obs)]
        if c.get("chartType") == "scatter":
            attendu = [p for p in attendu if p[1] is not None]
        if len(points) != len(attendu) or any(not (_meme(p.get("x"), x) and _meme(p.get("y"), y)) for p, (x, y) in zip(points, attendu)):
            pb.append(f"série {s.get('seriesKey')} : valeurs différentes des cellules du tableau")
        entete = cellule(d, tete) if tete is not None else None
        texte = _texte((entete or {}).get("value"))[:120]
        if d in noms:
            if s.get("label") != noms[d]:
                pb.append(f"série {s.get('seriesKey')} : nom différent du nom demandé")
        elif s.get("label") != (texte or f"Série {donnees.index(d) + 1}"):
            pb.append(f"série {s.get('seriesKey')} : nom différent de l'en-tête du tableau")
    if series and any(d not in {par_cle.get(s.get("seriesKey")) for s in series} for d in donnees if d not in eteintes):
        pb.append("série sélectionnée absente du graphique")
    if parts:
        actives = [d for d in donnees if d not in eteintes]
        if len(actives) != 1 or len(parts) != len(obs):
            pb.append("parts différentes de la sélection du tableau")
        else:
            for p, o, x in zip(parts, obs, xs):
                if par_cle.get(p.get("sliceKey")) != f"obs:{o}" or not _meme(p.get("value"), _nombre_lu(cellule(actives[0], o))):
                    pb.append(f"part {p.get('sliceKey')} : valeur différente de la cellule du tableau")
                elif p.get("label") != noms.get(f"obs:{o}", str(x)[:120]):
                    pb.append(f"part {p.get('sliceKey')} : libellé différent du tableau")
    return pb
