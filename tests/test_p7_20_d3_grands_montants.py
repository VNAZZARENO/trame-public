"""P7-20 — D3 après contre-audit : décimales AUTOMATIQUES d'un résultat de formule (format déduit « auto »), indépendantes
de la grandeur du montant. Défaut corrigé : une tolérance proportionnelle au montant (1e-9 × |v|) effaçait les décimales
des grands montants (1 000 000 000,25 affiché sans décimales). Règle : valeur arrondie à 15 chiffres significatifs
(précision décimale garantie d'un double IEEE-754 : aucun artefact binaire), zéros finaux retirés, 6 décimales au plus
(contrat). Format choisi, saisie, pourcentage, devise : inchangés. La valeur brute n'est jamais modifiée."""
import copy

import pytest

from trame import export_formats as F
from trame.export_tableaux import format_affiche

AUTO = {"kind": "number", "decimals": 0, "currency": None, "auto": True}
ESPACES = {ord(chr(0x202F)): " ", ord(chr(0xA0)): " "}

# (valeur brute, décimales affichées attendues, texte attendu)
CAS = [
    (9.18, 2, "9,18"),
    (6.12 * 1.5, 2, "9,18"),                                  # 9.180000000000001 : artefact binaire d'un calcul
    (100000.1234, 4, "100 000,1234"),
    (100000000.1234, 4, "100 000 000,1234"),
    (1000000000.25, 2, "1 000 000 000,25"),
    (-1000000000.25, 2, "-1 000 000 000,25"),
    (7.0, 0, "7"),
    (7, 0, "7"),
    (7.125, 3, "7,125"),
    (0.005, 3, "0,005"),
    (0.1 + 0.2, 1, "0,3"),                                    # 0.30000000000000004
    (0.050000000000000044, 2, "0,05"),
    (1 / 3, 6, "0,333333"),                                   # limite du contrat
    (2 / 3, 6, "0,666667"),
    (123.4567891, 6, "123,456789"),
    # précision MACHINE : la plus courte écriture qui identifie la valeur stockée (repr / String) ; elle est affichée en
    # entier jusqu'à 6 décimales (contrat), même au-delà de 15 chiffres significatifs ; le bruit binaire, jamais
    (1000000000.123456, 6, "1 000 000 000,123456"),
    (-1000000000.123456, 6, "-1 000 000 000,123456"),
    (10000000000000.12, 2, "10 000 000 000 000,12"),          # valeur binaire exacte : …,119140625 (bruit non affiché)
    (-10000000000000.12, 2, "-10 000 000 000 000,12"),
    (1e15 + 0.1, 1, "1 000 000 000 000 000,1"),              # repr : 1000000000000000.1 (binaire exact …,125)
    (123456789.12345679, 6, "123 456 789,123457"),            # plus de 6 décimales : arrondi à la limite du contrat
    (0.0, 0, "0"),                                            # (-0.0 s'affiche « -0 » : formatage antérieur, hors D3)
]


def cellule(v):
    return {"value": v, "bindingId": None, "formula": {"expr": "=x"}}


@pytest.mark.parametrize("valeur,decimales,texte", CAS, ids=[repr(c[0]) for c in CAS])
def test_resultat_de_formule_decimales_significatives(valeur, decimales, texte):
    cel = cellule(valeur)
    avant = copy.deepcopy(cel)
    fmt = format_affiche(cel, AUTO)
    assert fmt["decimals"] == decimales
    assert F.texte_cellule(valeur, fmt)[0].translate(ESPACES) == texte
    assert cel == avant and (cel["value"] == valeur or valeur != valeur)          # valeur brute strictement inchangée
    assert AUTO == {"kind": "number", "decimals": 0, "currency": None, "auto": True}   # format d'origine non modifié


def test_format_minimum_et_formats_non_automatiques_respectes():
    deux = dict(AUTO, decimals=2)
    assert format_affiche(cellule(7.0), deux)["decimals"] == 2                    # jamais moins que le format (7,00)
    assert format_affiche(cellule(1000000000.25), deux) is deux
    choisi = {"kind": "number", "decimals": 0, "currency": None}
    assert format_affiche(cellule(1000000000.25), choisi) is choisi                 # format choisi : respecté
    for autre in ({"kind": "percent", "decimals": 1, "currency": None, "auto": True},
                  {"kind": "currency", "decimals": 2, "currency": "EUR", "auto": True}):
        assert format_affiche(cellule(1000000000.255), autre) is autre               # pourcentage, devise : inchangés
    saisie = {"value": 1000000000.25, "bindingId": None}
    assert format_affiche(saisie, AUTO) is AUTO                                      # saisie : décimales tapées (workspace.js)
    for v in (True, None, "", "1,5", float("nan"), float("inf")):
        assert format_affiche(cellule(v), AUTO) is AUTO
