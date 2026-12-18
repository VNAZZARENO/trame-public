"""P11-37 B : normalisation des chemins Excel côté serveur, AVANT les contrôles de sécurité, sans les assouplir.
Classeur SYNTHÉTIQUE dans un dossier de test ; aucune racine de production. Vérifie aussi le contrat `excelLink.identity`."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import Settings  # noqa: E402
from excel_synthetique import reporting  # noqa: E402
from trame import excel_source as E  # noqa: E402
from trame import projets  # noqa: E402


@pytest.fixture()
def cadre(tmp_path):
    base = tmp_path / "Racine autorisee"
    (base / "Dossier avec espaces").mkdir(parents=True)
    f = base / "Dossier avec espaces" / "TEST.xlsx"
    reporting(str(f))
    (tmp_path / "Hors racine").mkdir()
    reporting(str(tmp_path / "Hors racine" / "SECRET.xlsx"))
    r = Settings(data_dir=tmp_path / "data")
    r.excel_racines = {"TEST": str(base)}
    return r, base, f, tmp_path


def loc(r, texte):
    return E.localiser(r, {"chemin": texte})[:2]


def test_normaliser_chemin_formes_acceptees():
    n = E.normaliser_chemin
    p = r"X:\Dossier\Utilisateur\TEST.xlsx"
    assert n(f'"{p}"') == p and n(p) == p
    assert n(f'   "{p}"   ') == p and n(f'\t"{p}"\n') == p
    assert n(f'" {p} "') == p                                     # espaces laissés à l'intérieur de la paire
    assert n("\u201c" + p + "\u201d") == p                        # guillemets typographiques appariés
    assert n(r'X:\Mes dossiers\Rapport  final.xlsx') == r'X:\Mes dossiers\Rapport  final.xlsx'   # espaces internes intacts
    assert n("X:\\Rapport \u201cfinal\u201d.xlsx") == "X:\\Rapport \u201cfinal\u201d.xlsx"      # guillemets internes d'un nom de fichier valide


@pytest.mark.parametrize("texte", ['"{p}', '{p}"', '""{p}""', "\u201c{p}", "{p}\u201d", "\u201c{p}\"", '"{p}\u201d', '"', '""', '"" ', "", "   ",
                                   "\u201d{p}\u201c", "\u00ab{p}\u00bb", '"{p}" "{p}"'])
def test_normaliser_chemin_guillemets_mal_apparies_refuses(texte):
    p = r"X:\Dossier\Utilisateur\TEST.xlsx"
    with pytest.raises(E.ErreurExcel):
        E.normaliser_chemin(texte.replace("{p}", p))


def test_localiser_avec_et_sans_guillemets_et_espaces(cadre):
    r, base, f, _ = cadre
    attendu = ("TEST", "Dossier avec espaces/TEST.xlsx")
    for texte in (str(f), f'"{f}"', f'  "{f}"  ', f'" {f} "', "\u201c" + str(f) + "\u201d", "TEST\\Dossier avec espaces\\TEST.xlsx",
                  '"TEST\\Dossier avec espaces\\TEST.xlsx"'):
        assert loc(r, texte) == attendu, texte


def test_localiser_guillemets_mal_apparies_refus_explicite(cadre):
    r, base, f, _ = cadre
    for texte in (f'"{f}', f'{f}"', f'""{f}""', "\u201c" + str(f), str(f) + "\u201d"):
        with pytest.raises(E.ErreurExcel) as exc:
            loc(r, texte)
        assert "guillemets" in str(exc.value), (texte, str(exc.value))


def test_securite_inchangee_derriere_les_guillemets(cadre):
    r, base, f, tmp = cadre
    secret = tmp / "Hors racine" / "SECRET.xlsx"
    cas = {
        "hors racine": f'"{secret}"',
        "dossier parent": f'"{base}\\..\\Hors racine\\SECRET.xlsx"',
        "dossier parent relatif": '"TEST\\..\\..\\Hors racine\\SECRET.xlsx"',
        "autre lecteur": '"C:\\Windows\\win.xlsx"',
        "UNC": '"\\\\serveur\\partage\\x.xlsx"',
        "racine inconnue": '"AUTRE\\x.xlsx"',
        "extension": f'"{f.with_suffix(".xls")}"',
        "fichier temporaire Excel": f'"{base}\\Dossier avec espaces\\~$TEST.xlsx"',
        "nom réservé": f'"{base}\\CON.xlsx"',
    }
    for nom, texte in cas.items():
        with pytest.raises(E.ErreurExcel) as exc:
            loc(r, texte)
        assert exc.value.statut in (403, 404, 422), (nom, exc.value.statut)
        assert str(tmp) not in str(exc.value), nom           # jamais de chemin du serveur dans un message
    # même refus sans guillemets : la normalisation ne change aucune décision de sécurité
    for nom, texte in cas.items():
        with pytest.raises(E.ErreurExcel):
            loc(r, texte.strip('"'))


def test_forme_racine_chemin_des_liaisons_enregistrees_inchangee(cadre):
    """Anciennes liaisons : { root, path } machine, jamais normalisées ni assouplies."""
    r, base, f, _ = cadre
    assert E.localiser(r, {"root": "TEST", "path": "Dossier avec espaces/TEST.xlsx"})[:2] == ("TEST", "Dossier avec espaces/TEST.xlsx")
    for chemin in ('"Dossier avec espaces/TEST.xlsx"', "../Hors racine/SECRET.xlsx", "Dossier avec espaces/../x.xlsx", "Dossier avec espaces/TEST.xlsx”"):
        with pytest.raises(E.ErreurExcel):
            E.localiser(r, {"root": "TEST", "path": chemin})


def test_lecture_seule_empreinte_du_classeur_inchangee(cadre):
    import hashlib
    r, base, f, _ = cadre
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    res = E.lire(r, {"chemin": f'  "{f}"  '}, [{"type": "table", "name": "Tableau_Perf", "sheet": "Performances"}])
    assert res["resultats"][0]["ok"] and (res["source"]["root"], res["source"]["path"]) == ("TEST", "Dossier avec espaces/TEST.xlsx")
    assert hashlib.sha256(f.read_bytes()).hexdigest() == h


def _projet_avec_liaison(identity=None, brut=False):
    el = {"kind": "table", "excelLink": {"automationId": "axl-aaaaaaaa", "name": "T", "kind": "table", "keys": {"columns": [], "rows": []},
          "source": {"root": "TEST", "path": "a/b.xlsx", "sheet": "S", "objectType": "table", "objectName": "N", "scope": None}, "lastRefresh": None},
          "content": {"columns": [], "rows": []}}
    if identity is not None:
        el["excelLink"]["identity"] = identity
    erreurs = []
    projets.erreurs_liaison_excel(el, erreurs.append)
    return erreurs


def test_contrat_identity():
    assert _projet_avec_liaison() == []                      # ancienne liaison : valide
    assert _projet_avec_liaison("label") == [] and _projet_avec_liaison("position") == []
    for mauvais in ("Position", "", "libelle", 1, ["position"]):
        assert any("identity" in e for e in _projet_avec_liaison(mauvais)), mauvais
