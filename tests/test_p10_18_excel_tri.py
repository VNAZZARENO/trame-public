"""P10-18 (arbitrage 2C) : tableaux reliés à Excel — modification locale, actualisation autoritaire, styles conservés,
tri automatique, aucune écriture dans les classeurs sources (empreintes avant / après). Sans navigateur (Node de Playwright)."""
import hashlib

from test_p9_12_excel_modele import NODE, RACINE, _lancer, fixtures, pytestmark  # noqa: F401


def test_tri_et_valeurs_locales_tableau_excel(fixtures):  # noqa: F811
    d, chemin = fixtures
    empreintes = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.glob("*.xlsx"))}
    avant = empreintes()
    assert len(avant) == 3
    code, sortie = _lancer(RACINE / "tests" / "p10_18_excel_tri.js", RACINE, chemin)
    print(sortie)
    assert code == 0 and "TOUT OK" in sortie, sortie
    assert empreintes() == avant                      # classeurs sources jamais modifiés par TRAME
