"""P10-12 — export PDF de l'axe Y (même moteur de rendu que le Workspace) : format des valeurs (pourcentage, devise, décimales), limites, axe masqué,
graduations secondaires tracées. Lecture indépendante par Poppler (pdftotext) et par le lecteur de tracés vectoriels. Valeurs brutes inchangées."""
import os
import re
import subprocess
from pathlib import Path

from conftest import poppler
from test_p10_11_axes_pdf import exporter_pdf

PTS = [("2026-01-01", 5.0), ("2026-02-01", 12.5), ("2026-03-01", 8.0)]
FMT = lambda k, d, c=None: {"kind": k, "decimals": d, "currency": c}  # noqa: E731


def texte(pdf, tmp_path, nom):
    f = tmp_path / f"{nom}.pdf"
    f.write_bytes(pdf)
    if os.environ.get("TRAME_P10_PREUVES"):                                             # PDF réels joints aux preuves
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "pdf"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"P10-12_{nom}.pdf").write_bytes(pdf)
    return subprocess.run([poppler("pdftotext"), "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def y(client, enregistrer, axe_y):
    return exporter_pdf(client, enregistrer, {"timeScale": "index", "labelFormat": "monthYear"}, PTS, y=axe_y)


def test_pdf_format_pourcentage_devise_et_decimales(client, enregistrer, tmp_path):
    pct = texte(y(client, enregistrer, {"min": 0, "max": 15, "format": FMT("percent", 2)}), tmp_path, "pct")
    assert re.findall(r"\d+[,.]\d{2}\s*%", pct), pct                                    # pourcentage, 2 décimales (valeur 12,5 jamais ×100)
    assert not re.search(r"\b1[0-9]{3}[,.]\d{2}\s*%", pct)                              # aucune graduation de type 1250 %
    usd = texte(y(client, enregistrer, {"min": 0, "max": 15, "format": FMT("currency", 0, "USD")}), tmp_path, "usd")
    eur = texte(y(client, enregistrer, {"min": 0, "max": 15, "format": FMT("currency", 0, "EUR")}), tmp_path, "eur")
    assert "$" in usd and "€" not in usd and "€" in eur and "$" not in eur             # changer de devise change le symbole seulement
    nb3 = texte(y(client, enregistrer, {"min": 0, "max": 15, "format": FMT("number", 3)}), tmp_path, "nb3")
    assert re.findall(r"\d+[,.]\d{3}\b", nb3), nb3


def test_pdf_limites_et_axe_masque(client, enregistrer, tmp_path):
    t = texte(y(client, enregistrer, {"min": 0, "max": 20, "format": FMT("number", 0)}), tmp_path, "lim")
    nombres = [int(n) for n in re.findall(r"(?m)^\s*(\d+)\s", t)] or [int(n) for n in re.findall(r"\b(\d{1,2})\b", t)]
    assert 20 in nombres and 0 in nombres                                              # limites manuelles 0 et 20 portées par l'axe
    masque = texte(y(client, enregistrer, {"show": False, "min": 0, "max": 20, "format": FMT("number", 0)}), tmp_path, "masque")
    assert "20" in t and not re.search(r"(?m)^\s*20\s", masque)                        # axe masqué : plus de graduations de l'axe Y


def test_pdf_graduations_secondaires_y_tracees(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes

    def traits(ticks):
        pdf = y(client, enregistrer, {"min": 0, "max": 20, "format": FMT("number", 0), "ticks": ticks})
        return sum(1 for f in formes(pdf) if f["type"] == "polyline" and len(f["pts"]) == 2 and f["stroke"])
    aucune = traits({"majorStep": 5, "minorMode": "none"})
    auto = traits({"majorStep": 5, "minorMode": "auto"})
    perso = traits({"majorStep": 5, "minorMode": "custom", "minorStep": 1})
    assert auto - aucune == 4 and perso - aucune == 21, (aucune, auto, perso)           # 2,5 ; 7,5 ; 12,5 ; 17,5 / 21 graduations de 1


def test_pdf_d3_graduations_dans_les_limites_et_donnees_hors_zone(client, enregistrer, tmp_path):
    from test_p10_11_axes_pdf import exporter_pdf as ex
    t = texte(ex(client, enregistrer, {"timeScale": "index", "labelFormat": "monthYear"}, [("2026-01-01", 1.0), ("2026-02-01", 2.0), ("2026-03-01", 3.0)],
                 y={"min": 0.3, "max": 4.7, "format": FMT("number", 1), "ticks": {"majorStep": 1, "minorMode": "none"}}), tmp_path, "D3A_0_3_4_7")
    graduations = sorted(set(re.findall(r"(?<![\d,])(\d),0(?!\d)", t)))
    assert graduations == ["1", "2", "3", "4"], graduations                              # ni 0,0 ni 5,0 : graduations dans [0,3 ; 4,7]
    hors = texte(ex(client, enregistrer, {"timeScale": "index", "labelFormat": "monthYear"}, [("2026-01-01", 2.0), ("2026-02-01", 22.0), ("2026-03-01", 3.0)],
                    y={"min": 0, "max": 10, "format": FMT("number", 1)}, style={"dataLabels": {"show": True, "position": "auto"}}), tmp_path, "D3B_22_max_10")
    assert "22,0" not in hors and "2,0" in hors and "3,0" in hors                         # l'étiquette de 22 (hors zone) n'est pas écrite ; 2 et 3 le sont
