"""Faux DataLoader QUOTIDIEN, entièrement synthétique, pour le benchmark synthétique (P11-36) : aucun accès au DataLoader réel.

API lue par trame/donnees.py : /universes, /universes/<u>/members, /quality, /series. Séries à niveaux déterministes sur les jours
ouvrés ; ETAT["cache"] masque les N dernières dates (simule des observations qui n'ont pas encore été publiées), ETAT["panne"] liste
des tickers dont la lecture échoue (500), ETAT["revision"] décale d'un facteur le niveau d'une date passée (donnée révisée).
"""
from __future__ import annotations

import json
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from trame import regles_dates

ETAT = {"cache": 2, "panne": set(), "revision": None}   # revision : (ticker, 'AAAA-MM-JJ', facteur)
SERIES = [   # (univers, ticker, libellé, base)
    ("bm_actions", "ACT1", "Action Alpha", 100), ("bm_actions", "ACT2", "Action Beta", 80), ("bm_actions", "USA", "Indice USA", 5000),
    ("bm_obl", "OBL", "Obligations Europe", 100), ("bm_change", "EURUSD", "Change EUR/USD", 1.1),
    ("bm_actions", "TRI", "Indice Europe Total Return", 1000), ("bm_taux", "TX10", "Taux OAT 10 ans", 3.0),   # V158 : compatibilité (D1)
]
UNIVERS = [{"universe": u, "name": n, "in_store": True, "data_age_bd": 1, "last_run": {"status": "ok", "finished_at": "2026-01-15T08:00:00+00:00"}}
           for u, n in (("bm_actions", "Actions synthétiques"), ("bm_obl", "Obligations synthétiques"), ("bm_change", "Changes synthétiques"), ("bm_taux", "Taux synthétiques"))]
DEBUT = date(2025, 1, 1)


def dernier_jour_ouvre() -> date:
    d = date.fromisoformat(regles_dates.date_paris())
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def toutes_les_dates() -> list[date]:
    out, d, fin = [], DEBUT, dernier_jour_ouvre()
    while d <= fin:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def niveaux(ticker: str) -> list[tuple[str, float]]:
    """(date, niveau) visibles : chaque série suit sa propre marche déterministe (±1 %, change ±0,3 %)."""
    base = next(s[3] for s in SERIES if s[1] == ticker)
    graine = sum(map(ord, ticker))
    amplitude = 301 if ticker == "EURUSD" else 2001
    pas = 100000 if ticker != "EURUSD" else 100000
    v, out = float(base), []
    dates = toutes_les_dates()
    for i, d in enumerate(dates):
        v = v * (1 + (((graine * (i + 3) * 7919) % amplitude) - amplitude // 2) / pas)
        out.append((d.isoformat(), round(v, 6)))
    visibles = out[: len(out) - ETAT["cache"]] if ETAT["cache"] else out
    rev = ETAT["revision"]
    if rev and rev[0] == ticker:
        visibles = [(d, round(x * rev[2], 6) if d == rev[1] else x) for d, x in visibles]
    return visibles


class Faux(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, corps, code=200):
        donnee = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(donnee)

    def do_GET(self):
        url = urlparse(self.path)
        m = url.path.removeprefix("/api").strip("/").split("/")
        if m == ["universes"]:
            return self._json(UNIVERS)
        if m == ["labels"]:
            return self._json([])
        if len(m) == 3 and m[2] == "members":
            fin = niveaux("ACT1")[-1][0]
            return self._json([{"ticker": t, "name": n, "description": "Série synthétique (test)", "status": "active", "first_valid": DEBUT.isoformat(), "last_valid": fin}
                               for u, t, n, _ in SERIES if u == m[1]])
        if len(m) == 3 and m[2] == "quality":
            fin = niveaux("ACT1")[-1][0]
            return self._json([{"field": "PX_LAST", "first_date": DEBUT.isoformat(), "last_date": fin, "frequency": "quotidienne", "update_frequency": "quotidienne", "missing_active": []}])
        if len(m) == 3 and m[2] == "series":
            ticker = parse_qs(url.query)["tickers"][0]
            if ticker in ETAT["panne"]:
                return self._json({"erreur": "panne simulée"}, 500)
            if not any(t == ticker for _, t, _, _ in SERIES):
                return self._json({"erreur": "ticker inconnu"}, 404)
            niv = niveaux(ticker)
            return self._json({"dates": [d for d, _ in niv], "tickers": [ticker], ticker: [v for _, v in niv]})
        self._json({"erreur": "inconnu"}, 404)


class Serveur(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True


def demarrer():
    s = Serveur(("127.0.0.1", 0), Faux)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}/api"
