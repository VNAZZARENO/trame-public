"""Faux DataLoader FINANCIER, entièrement synthétique, pour tester les tableaux reliés sans données réelles.

Compatible avec l'API que lit Trame (trame/donnees.py) : /universes, /universes/<u>/members, /quality, /series.
Tickers fictifs « ZZ… XX », univers « fixture_* ». Deux versions des valeurs : ETAT["version"] = 1 puis 2 simule une
mise à jour des sources (seule la dernière valeur de chaque série change). Aucune donnée n'est réelle.

Utilisé par tests/atelier/test_finance_synthetique.py et par tests/outils/demo_finance_synthetique.py.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ETAT = {"version": 1}
_VERROU = threading.Lock()

# (univers, ticker, champ, libellé, dernière valeur v1, dernière valeur v2)
SERIES = [
    ("fixture_actions", "ZZAP XX", "PX_LAST", "Société Alpha Fictive", 102.35, 104.9),
    ("fixture_actions", "ZZBQ XX", "PX_LAST", "Banque Beta Fictive", 48.1, 46.72),
    ("fixture_taux", "ZZTX10 XX", "YIELD", "Taux fictif 10 ans", 3.125, 3.305),
    ("fixture_taux", "ZZTX2 XX", "YIELD", "Taux fictif 2 ans", 2.48, 2.41),
    ("fixture_change", "ZZEURUSD XX", "PX_LAST", "Change fictif EUR/USD", 1.0842, 1.0915),
]
UNIVERS = [
    {"universe": u, "label": l, "in_store": True, "data_age_bd": 1, "last_run": {"status": "ok", "finished_at": "2026-01-15T08:00:00+00:00"}}
    for u, l in (("fixture_actions", "Actions fictives"), ("fixture_taux", "Taux fictifs"), ("fixture_change", "Change fictif"))
]


def serie_id(ticker):
    s = next(x for x in SERIES if x[1] == ticker)
    return f"{s[0]}|{s[1]}|{s[2]}"


def derniere(ticker, version=None):
    s = next(x for x in SERIES if x[1] == ticker)
    return s[4] if (version or ETAT["version"]) == 1 else s[5]


def poser_version(v):
    with _VERROU:
        ETAT["version"] = v


def _valeurs(ticker):
    """12 fins de mois fictives : une rampe douce qui finit sur la dernière valeur de la version courante."""
    fin = derniere(ticker)
    return [round(fin * (0.94 + 0.005 * m), 4) for m in range(11)] + [fin]


class FauxDataLoaderFinance(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, corps, code=200):
        donnee = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(donnee)

    def do_POST(self):   # démonstration manuelle : /admin/version/2 publie les nouvelles valeurs
        morceaux = urlparse(self.path).path.strip("/").split("/")
        if morceaux[:2] == ["admin", "version"] and len(morceaux) == 3 and morceaux[2] in ("1", "2"):
            poser_version(int(morceaux[2]))
            return self._json({"version": ETAT["version"]})
        self._json({"erreur": "inconnu"}, 404)

    def do_GET(self):
        url = urlparse(self.path)
        morceaux = url.path.removeprefix("/api").strip("/").split("/")
        if morceaux == ["universes"]:
            return self._json(UNIVERS)
        if len(morceaux) == 3 and morceaux[2] == "members":
            return self._json([{"ticker": t, "name": nom, "description": "Série fictive (test)", "status": "active",
                                "first_valid": "2020-01-01", "last_valid": "2026-01-14"}
                               for u, t, _, nom, _, _ in SERIES if u == morceaux[1]])
        if len(morceaux) == 3 and morceaux[2] == "quality":
            champs = sorted({c for u, _, c, _, _, _ in SERIES if u == morceaux[1]})
            return self._json([{"field": c, "first_date": "2020-01-01", "last_date": "2026-01-14", "frequency": "quotidienne",
                                "update_frequency": "quotidienne", "missing_active": []} for c in champs])
        if len(morceaux) == 3 and morceaux[2] == "series":
            ticker = parse_qs(url.query)["tickers"][0]
            if not any(t == ticker for _, t, _, _, _, _ in SERIES):
                return self._json({"erreur": "ticker inconnu"}, 404)
            return self._json({"dates": [f"2025-{m:02d}-28" for m in range(1, 13)], "tickers": [ticker], ticker: _valeurs(ticker)})
        self._json({"erreur": "inconnu"}, 404)


class ServeurFaux(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


def demarrer(port=0):
    """Lance le faux DataLoader dans un fil ; renvoie (serveur, url de base « …/api »)."""
    serveur = ServeurFaux(("127.0.0.1", port), FauxDataLoaderFinance)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    return serveur, f"http://127.0.0.1:{serveur.server_address[1]}/api"


def tableau_finance():
    """Tableau de démonstration : 4 instruments ; la colonne « Dernier » est à relier (liaisons vides), le reste est libre."""
    lignes = [("ZZ Alpha", "ZZAP XX", 1.8, "Action"), ("ZZ Beta", "ZZBQ XX", -2.9, "Banque"),
              ("Taux 10 ans", "ZZTX10 XX", 0.18, "Souverain"), ("EUR/USD", "ZZEURUSD XX", 0.67, "Change")]
    fmt = lambda kind, d: {"kind": kind, "decimals": d, "currency": None}
    return {
        "elementId": "el-fin", "kind": "table", "name": "Tableau financier de test", "description": "Jeu synthétique (faux DataLoader)",
        "layout": {"x": 0.05, "y": 0.08, "width": 0.6, "height": 0.42, "rotation": 0}, "locked": False,
        "detection": {"detected": True, "origin": "user-inserted"},
        "bindings": [{"bindingId": f"b-fin-{i + 1}", "role": "cell", "label": f"{n} — Dernier", "seriesId": None, "universeId": None}
                     for i, (n, _, _, _) in enumerate(lignes)],
        "content": {"columns": [{"columnKey": c, "header": h} for c, h in (("c1", "Instrument"), ("c2", "Dernier"), ("c3", "Var. (%)"), ("c4", "Type"))],
                    "rows": [{"rowKey": f"r{i + 1}", "cells": {"c1": {"value": n, "bindingId": None}, "c2": {"value": 0, "bindingId": f"b-fin-{i + 1}"},
                                                               "c3": {"value": v, "bindingId": None}, "c4": {"value": t, "bindingId": None}}}
                             for i, (n, _, v, t) in enumerate(lignes)]},
        "style": {"fontFamily": "Calibri", "fontSizePt": 11, "headerBackground": "#1D4274", "headerColor": "#FFFFFF", "bodyColor": "#101828",
                  "borderColor": "#DFE4EA", "zebra": False, "showHeader": True,
                  "columnStyles": {"c1": {"align": "left", "widthRatio": None, "format": fmt("text", 0)},
                                   "c2": {"align": "right", "widthRatio": None, "format": fmt("number", 2)},
                                   "c3": {"align": "right", "widthRatio": None, "format": fmt("number", 2)},
                                   "c4": {"align": "left", "widthRatio": None, "format": fmt("text", 0)}}},
        "_tickers": [t for _, t, _, _ in lignes],
    }
