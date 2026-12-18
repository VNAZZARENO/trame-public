"""P9-12 D6 : le fichier effectivement OUVERT est le fichier autorise (course controle -> ouverture, liens, jonctions).

Classeurs SYNTHETIQUES dans des dossiers temporaires uniquement. La course est reproduite de facon deterministe : le
remplacement a lieu exactement entre `localiser` (controle du chemin) et l'ouverture, dans une fixture isolee."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excel_synthetique as X  # noqa: E402

from config import Settings  # noqa: E402
from trame import excel_source as E  # noqa: E402

CLASSEUR = "Reporting_Synthetique.xlsx"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture()
def env(tmp_path):
    racine = tmp_path / "recette"
    (racine / "Sous").mkdir(parents=True)
    X.reporting(racine / CLASSEUR)
    X.reporting(racine / "Sous" / CLASSEUR)
    dehors = tmp_path / "dehors"
    (dehors / "Sous").mkdir(parents=True)
    X.reporting(dehors / "Secret.xlsx", version=2)           # contenu DIFFERENT : toute fuite se voit a l'empreinte
    X.reporting(dehors / "Sous" / CLASSEUR, version=2)
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(racine)}
    gardes = [racine / CLASSEUR, racine / "Sous" / CLASSEUR, dehors / "Secret.xlsx", dehors / "Sous" / CLASSEUR]
    empreintes = {p: sha(p) for p in gardes}
    yield reglages, racine, dehors, empreintes
    for p, h in empreintes.items():                          # integrite : aucun classeur source modifie
        assert sha(p) == h, f"classeur modifie : {p.name}"


def contre_la_course(monkeypatch, action):
    """Execute `action()` juste APRES le controle du chemin et AVANT l'ouverture."""
    nom = "_localiser_complet" if hasattr(E, "_localiser_complet") else "localiser"
    vrai = getattr(E, nom)

    def piege(*a, **k):
        res = vrai(*a, **k)
        action()
        return res
    monkeypatch.setattr(E, nom, piege)


def jonction(lien: Path, cible: Path):
    subprocess.run(["cmd", "/c", "mklink", "/J", str(lien), str(cible)], check=True, capture_output=True)


def test_fichier_autorise_normal(env):
    reglages, racine, dehors, emp = env
    r = E.inspecter(reglages, {"chemin": "recette\\" + CLASSEUR})
    assert r["empreinte"]["sha256"] == emp[racine / CLASSEUR]


def test_lien_symbolique_deja_present(env):
    reglages, racine, dehors, emp = env
    try:
        os.symlink(dehors / "Secret.xlsx", racine / "Lien.xlsx")
    except OSError:
        pytest.skip("creation de lien symbolique non autorisee sur ce poste (privilege)")
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(reglages, {"chemin": "recette\\Lien.xlsx"})
    assert exc.value.statut == 403


def test_lien_physique_deja_present(env):
    """Lien physique posé dans la racine vers un classeur HORS racine : fichier ordinaire pour tous les contrôles de chemin."""
    reglages, racine, dehors, emp = env
    try:
        os.link(dehors / "Secret.xlsx", racine / "Physique.xlsx")
    except OSError:
        pytest.skip("creation de lien physique non autorisee sur ce poste")
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(reglages, {"chemin": "recette\\Physique.xlsx"})
    assert exc.value.statut == 403


@pytest.mark.skipif(sys.platform != "win32", reason="jonctions NTFS")
def test_jonction_deja_presente(env):
    reglages, racine, dehors, emp = env
    jonction(racine / "Raccourci", dehors)
    try:
        with pytest.raises(E.ErreurExcel) as exc:
            E.inspecter(reglages, {"chemin": "recette\\Raccourci\\Secret.xlsx"})
        assert exc.value.statut == 403
    finally:
        os.rmdir(racine / "Raccourci")


def test_remplacement_du_fichier_entre_controle_et_ouverture(env, monkeypatch):
    """Le fichier controle est remplace par un autre fichier (lien physique vers un classeur HORS racine)."""
    reglages, racine, dehors, emp = env
    cible = racine / "Cible.xlsx"
    X.reporting(cible)

    def remplacer():
        cible.unlink()
        os.link(dehors / "Secret.xlsx", cible)
    contre_la_course(monkeypatch, remplacer)
    try:
        r = E.inspecter(reglages, {"chemin": "recette\Cible.xlsx"})
        fuite = r["empreinte"]["sha256"] == emp[dehors / "Secret.xlsx"]
    except E.ErreurExcel as exc:
        assert exc.statut in (403, 409), exc
        fuite = False
    assert not fuite, "le contenu d'un fichier HORS racine a ete lu"


def test_remplacement_par_lien_symbolique_entre_controle_et_ouverture(env, monkeypatch):
    reglages, racine, dehors, emp = env
    cible = racine / "Cible.xlsx"
    X.reporting(cible)
    try:
        sonde = racine / "sonde"
        os.symlink(dehors / "Secret.xlsx", sonde)
        sonde.unlink()
    except OSError:
        pytest.skip("creation de lien symbolique non autorisee sur ce poste (privilege)")

    def remplacer():
        cible.unlink()
        os.symlink(dehors / "Secret.xlsx", cible)
    contre_la_course(monkeypatch, remplacer)
    try:
        r = E.inspecter(reglages, {"chemin": "recette\Cible.xlsx"})
        fuite = r["empreinte"]["sha256"] == emp[dehors / "Secret.xlsx"]
    except E.ErreurExcel as exc:
        assert exc.statut in (403, 409), exc
        fuite = False
    finally:
        if cible.is_symlink():
            cible.unlink()
    assert not fuite, "le contenu d'un fichier HORS racine a ete lu"


@pytest.mark.skipif(sys.platform != "win32", reason="jonctions NTFS")
def test_remplacement_du_repertoire_parent_par_une_jonction(env, monkeypatch):
    reglages, racine, dehors, emp = env
    sous = racine / "Sous"
    mis_de_cote = racine / "Sous_original"

    def remplacer():
        sous.rename(mis_de_cote)
        jonction(sous, dehors / "Sous")
    contre_la_course(monkeypatch, remplacer)
    try:
        try:
            r = E.inspecter(reglages, {"chemin": "recette\\Sous\\" + CLASSEUR})
            fuite = r["empreinte"]["sha256"] == emp[dehors / "Sous" / CLASSEUR]
        except E.ErreurExcel as exc:
            assert exc.statut in (403, 409, 404), exc
            fuite = False
    finally:
        if sous.exists() and E._point_d_analyse(os.lstat(sous)):
            os.rmdir(sous)
        if mis_de_cote.exists():
            mis_de_cote.rename(sous)
    assert not fuite, "le contenu d'un fichier HORS racine a ete lu via un repertoire parent remplace"


def test_modification_pendant_la_lecture_toujours_refusee(env, monkeypatch):
    reglages, racine, dehors, emp = env
    vrai = os.stat

    def faux(p, *a, **k):
        st = vrai(p, *a, **k)
        if str(p).endswith(CLASSEUR) and "recette" in str(p):
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid, st.st_gid, st.st_size + 1,
                                   st.st_atime, st.st_mtime, st.st_ctime))
        return st
    monkeypatch.setattr(E.os, "stat", faux)
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(reglages, {"chemin": "recette\\" + CLASSEUR})
    assert exc.value.statut == 409


@pytest.mark.skipif(sys.platform != "win32", reason="partage administratif Windows")
def test_chemin_reseau_unc_si_disponible(env, tmp_path):
    """Racine exprimee en chemin UNC (partage administratif local) : lecture normale et refus des evasions, si le partage existe."""
    reglages, racine, dehors, emp = env
    unc = "\\\\localhost\\" + str(racine)[0] + "$" + str(racine)[2:]
    if not os.path.isdir(unc):
        pytest.skip("partage administratif \\\\localhost\\X$ indisponible : chemin reseau non testable ici")
    reglages.excel_racines = {"recette": unc}
    r = E.inspecter(reglages, {"chemin": "recette\\" + CLASSEUR})
    assert r["empreinte"]["sha256"] == emp[racine / CLASSEUR]
    jonction(racine / "Raccourci", dehors)
    try:
        with pytest.raises(E.ErreurExcel) as exc:
            E.inspecter(reglages, {"chemin": "recette\\Raccourci\\Secret.xlsx"})
        assert exc.value.statut == 403
    finally:
        os.rmdir(racine / "Raccourci")
