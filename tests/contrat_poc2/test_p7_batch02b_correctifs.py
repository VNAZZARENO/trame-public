"""P6-11 batch 02B — correctifs P1, P2, P4, P6, P7. Oracles INDÉPENDANTS du moteur (Python : Fraction exacte,
matcher de jokers récursif, règles de critères réécrites ici). Exécutés AVANT le patch (journal : défauts reproduits)
puis APRÈS.

Politique testée :
- P1 : texte comparé sans casse (minuscules Unicode, indépendantes de la langue du poste) ; accents, espaces et forme
  Unicode (NFC/NFD) conservés ; texte et nombre jamais confondus (P8).
- P2 : nombres « égaux » si identiques ou si |a−b| ≤ 4·2^-52·max(|a|,|b|) (≈ 4 ulp) ; aucune tolérance absolue :
  zéro n'égale que zéro. Recherche : une valeur exacte placée APRÈS une première valeur seulement proche rend le
  résultat ambigu → #VALEUR!, sauf si le résultat renvoyé est identique.
- P4 : RECHERCHEX, EQUIV, INDEX et la plage additionnée de SOMME.SI ne propagent que les erreurs qui peuvent changer
  le résultat ; NB.SI et la plage de critères restent intégralement lues.
- P6 : MEDIANE et ECARTYPE.STANDARD à plusieurs arguments ; INDEX sur une ligne avec un indice ; critères vides ;
  jokers * ? et ~ (échappement de * ? ~ seulement).
- P7 : « = » et « <> » sont complémentaires sur toute la plage ; > < >= <= ne retiennent que des nombres ;
  texte d'aspect numérique face à un critère numérique → #VALEUR! (C02, P8 conservé)."""
import math
import statistics
from fractions import Fraction

import pytest

SCRIPTS = ['formula-preview', 'formula-functions', 'formula-preview-graph', 'calculation-contract', 'calculation-model',
           'table-data', 'period-return-preview', 'date-selection','period-performance']
EPS = Fraction(1, 2 ** 52)
ACUTE = chr(0x301)          # accent aigu combinant (forme NFD)


@pytest.fixture(scope='module')
def engine(contrat):
    for name in SCRIPTS:
        contrat.add_script_tag(url='/static/js/atelier/' + name + '.js')
    return contrat


def calc(page, expr, cells=None):
    return page.evaluate('([e,c])=>DeckMaker.formulaPreview.calculate(e,r=>c[r.address],{functions:true})', [expr, cells or {}])


def num(page, expr, cells=None):
    r = calc(page, expr, cells)
    assert r['ok'], (expr, r)
    return r['value']['number']


def err(page, expr, cells=None):
    r = calc(page, expr, cells)
    assert not r['ok'], (expr, r)
    return r['error']['kind']


def graphe(page, formules, cellules):
    r = page.evaluate('([f,c])=>DeckMaker.formulaPreviewGraph.calculate(f,r=>c[r.address],{functions:true})', [formules, cellules])
    assert r['ok'], r
    return {k: (v['value']['number'] if v['ok'] else v['error']['kind']) for k, v in r['results'].items()}


def expr_critere(c):
    """Critère texte écrit littéralement dans la formule ; nombre lu en C1. (Une cellule C1 vide référencée donne
    #DONNEE!, C09 : le critère vide s'écrit donc "" dans la formule.)"""
    return '"' + c + '"' if isinstance(c, str) else 'C1'


def col(valeurs, c='A'):
    return {f'{c}{i + 1}': v for i, v in enumerate(valeurs)}


# ------------------------------------------------------------------ oracles indépendants
def proche(a, b):
    """P2 en arithmétique exacte (Fraction) : aucune erreur d'arrondi dans l'oracle lui-même."""
    if a == b:
        return True
    fa, fb = Fraction(a), Fraction(b)
    return abs(fa - fb) <= 4 * EPS * max(abs(fa), abs(fb))


def est_nombre(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def vide(v):
    return v is None or v == ''


def joker(motif, texte):
    """Matcher récursif mémoïsé (algorithme différent du moteur) ; motif déjà découpé en jetons."""
    jetons, i = [], 0
    while i < len(motif):
        ch = motif[i]
        if ch == '~':
            jetons.append(('lit', motif[i + 1])); i += 2
        else:
            jetons.append(('any', ch) if ch in '*?' else ('lit', ch)); i += 1
    memo = {}

    def m(j, k):
        if (j, k) not in memo:
            if j == len(jetons):
                r = k == len(texte)
            elif jetons[j] == ('any', '*'):
                r = m(j + 1, k) or (k < len(texte) and m(j, k + 1))
            elif k < len(texte) and (jetons[j] == ('any', '?') or jetons[j][1] == texte[k]):
                r = m(j + 1, k + 1)
            else:
                r = False
            memo[(j, k)] = r
        return memo[(j, k)]
    return m(0, 0)


def critere(c):
    """Oracle des critères ; renvoie une fonction cellule → bool, ou None si le critère doit être refusé."""
    if isinstance(c, bool):
        return None
    if est_nombre(c):
        op, x = '=', c
    else:
        op = next((o for o in ('<=', '>=', '<>', '<', '>', '=') if c.startswith(o)), '')
        reste = c[len(op):]; op = op or '='
        corps = reste[1:] if reste[:1] in ('+', '-') else reste
        if corps and all(ch.isdigit() or ch in ',.' for ch in corps) and corps.count(',') + corps.count('.') <= 1 \
                and any(ch.isdigit() for ch in corps) and corps[-1:] not in (',', '.') and not (corps[0] in ',.' and len(corps) == 1):
            x = float(reste.replace(',', '.'))
        elif reste == '':
            return (lambda v: vide(v)) if op == '=' else (lambda v: not vide(v)) if op == '<>' else None
        elif op not in ('=', '<>'):
            return None
        else:
            k = 0
            while k < len(reste):                       # ~ n'échappe que * ? ~ ; tout autre ~ : critère refusé
                if reste[k] == '~':
                    if reste[k + 1:k + 2] not in ('*', '?', '~'):
                        return None
                    k += 1
                k += 1
            t = reste.lower()
            egal = (lambda v: isinstance(v, str) and v != '' and joker(t, v.lower())) if any(ch in reste for ch in '*?~') \
                else (lambda v: isinstance(v, str) and v != '' and v.lower() == t)
            return egal if op == '=' else (lambda v: not egal(v))
    if op in ('=', '<>'):
        egal = lambda v: est_nombre(v) and proche(v, x)
        return egal if op == '=' else (lambda v: not egal(v))
    return {'>': lambda v: est_nombre(v) and v > x and not proche(v, x),
            '<': lambda v: est_nombre(v) and v < x and not proche(v, x),
            '>=': lambda v: est_nombre(v) and (v >= x or proche(v, x)),
            '<=': lambda v: est_nombre(v) and (v <= x or proche(v, x))}[op]


def position(cle, valeurs):
    """Oracle de recherche : première correspondance (texte sans casse, nombre proche) ; 'AMBIGU' si une valeur exacte
    suit une première valeur seulement proche ; None si absente."""
    premiere = None
    for i, v in enumerate(valeurs):
        if isinstance(cle, str):
            if isinstance(v, str) and v.lower() == cle.lower():
                return i
        elif est_nombre(v):
            if v == cle:
                return i if premiere is None else ('AMBIGU', premiere, i)
            if premiere is None and proche(v, cle):
                premiere = i
    return premiere


# ================================================================== P1 — casse
@pytest.mark.parametrize('cle,valeurs', [
    ('microsoft', ['Apple', 'MICROSOFT', 'Microsoft']), ('MICROSOFT', ['Microsoft']), ('Paris', ['PARIS']),
    ('école', ['ÉCOLE']), ('ecole', ['École', 'ÉCOLE']), ('Paris ', ['Paris', 'PARIS ']), ('ÄÖÜ', ['x', 'äöü']),
    ('straße', ['STRASSE']), ('e' + ACUTE, ['é']), ('Ñandú', ['ñANDÚ']), ('FUND_A', [105, 'FUND_A'])])
def test_p1_recherchex_equiv_sans_casse(engine, cle, valeurs):
    n = len(valeurs)
    cells = dict(col(valeurs), **col(list(range(10, 10 * n + 1, 10)), 'B'), C1=cle)
    attendu = position(cle, valeurs)
    if attendu is None:
        assert err(engine, f'=RECHERCHEX(C1;A1:A{n};B1:B{n})', cells) == 'NA'
        assert err(engine, f'=EQUIV(C1;A1:A{n};0)', cells) == 'NA'
    else:
        assert num(engine, f'=RECHERCHEX(C1;A1:A{n};B1:B{n})', cells) == 10 * (attendu + 1)
        assert num(engine, f'=EQUIV(C1;A1:A{n};0)', cells) == attendu + 1


def test_p1_nb_si_somme_si_sans_casse_et_types_conserves(engine):
    villes = ['Paris', 'PARIS', 'paris', 'Pàris', ' paris', 105, None]
    cells = dict(col(villes), **col([1, 2, 4, 8, 16, 32, 64], 'B'))
    assert num(engine, '=NB.SI(A1:A7;"paris")', cells) == sum(1 for v in villes if critere('paris')(v)) == 3
    assert num(engine, '=SOMME.SI(A1:A7;"PARIS";B1:B7)', cells) == 7
    assert num(engine, '=NB.SI(A1:A7;"<>Paris")', cells) == 4               # complément (P7)
    # P8 conservé : texte « 105 » et nombre 105 restent distincts ; aucune conversion
    assert err(engine, '=RECHERCHEX("105";A1:A2;B1:B2)', {'A1': 105, 'A2': 'x', 'B1': 1, 'B2': 2}) == 'TYPE'
    assert err(engine, '=NB.SI(A1:A2;105)', {'A1': '105', 'A2': 105}) == 'TYPE'
    assert num(engine, '=EQUIV("abc";A1:A2;0)', {'A1': 1, 'A2': 'ABC'}) == 2


# ================================================================== P2 — égalité numérique
def test_p2_zero_virgule_trois_calcule(engine):
    r = graphe(engine, {'A1': '=0,1+0,2', 'C1': '=EQUIV(0,3;A1:A3;0)', 'C2': '=RECHERCHEX(0,3;A1:A3;B1:B3)',
                        'C3': '=NB.SI(A1:A3;0,3)', 'C4': '=SOMME.SI(A1:A3;"=0,3";B1:B3)', 'C5': '=EQUIV(A1;A2:A3;0)'},
               {'A2': 0.5, 'A3': 0.3, 'B1': 10, 'B2': 20, 'B3': 30})
    assert 0.1 + 0.2 != 0.3 and proche(0.1 + 0.2, 0.3)                       # le défaut flottant existe bien
    # A1 (0,30000000000000004) est proche mais pas exact ; A3 (0,3) est exact et la SUIT → ambigu pour EQUIV
    assert r['C1'] == 'TYPE'
    assert r['C2'] == 'TYPE'                                                  # retours différents (10 ≠ 30) : ambigu
    assert r['C3'] == 2 and r['C4'] == 40
    assert r['C5'] == 2                                                       # clé calculée 0,30000000000000004 : A3 proche


def test_p2_proche_sans_ambiguite(engine):
    cells = {'A1': 0.1 + 0.2, 'A2': 0.5, 'B1': 10, 'B2': 20}
    assert num(engine, '=EQUIV(0,3;A1:A2;0)', cells) == 1
    assert num(engine, '=RECHERCHEX(0,3;A1:A2;B1:B2)', cells) == 10
    assert num(engine, '=RECHERCHEX(0,3;A1:A3;B1:B3)', dict(cells, A3=0.3, B3=10)) == 10   # retours identiques : non ambigu
    assert num(engine, '=EQUIV(0,3;A1:A2;0)', {'A1': 0.3, 'A2': 0.1 + 0.2}) == 1        # exacte d'abord : immédiate
    assert num(engine, '=EQUIV(0,3;A1:A2;0)', {'A1': 0.1 + 0.2, 'A2': 0.3 - 2 ** -54}) == 1   # deux proches, aucune exacte


PAIRES = [(0.0, -0.0), (0.0, 1e-300), (0.0, 5e-324), (1e-300, 1e-300 * (1 + 2 ** -51)), (5e-324, 1e-323),
          (1.0, 1 + 2 ** -50), (1.0, 1 + 2 ** -49), (1.0, 1 - 2 ** -51), (1.0, 1 + 1e-15), (1.0, 1 + 1e-12),
          (0.3, 0.3000001), (0.3, -0.3), (-0.3, -(0.1 + 0.2)), (1e308, math.nextafter(1e308, math.inf)),
          (1.7976931348623157e308, -1.7976931348623157e308), (123456789.12345, 123456789.12345 + 1e-7),
          (0.1 * 3, 0.3), (sum([0.1] * 10), 1.0), (0.1 + 0.2 - 0.3, 0.0), (2 / 3, 0.6666666666666666), (100, 100.00000000000003)]


@pytest.mark.parametrize('a,b', PAIRES)
def test_p2_politique_de_tolerance(engine, a, b):
    attendu = proche(a, b)
    r = calc(engine, '=EQUIV(A3;A1:A2;0)', {'A1': 'x', 'A2': b, 'A3': a})
    assert (r['ok'] and r['value']['number'] == 2) if attendu else (not r['ok'] and r['error']['kind'] == 'NA'), (a, b, r)
    assert num(engine, '=NB.SI(A1:A2;A3)', {'A1': 'x', 'A2': b, 'A3': a}) == (1 if attendu else 0)


def test_p2_valeurs_reellement_distinctes_jamais_confondues(engine):
    for a, b, ok in [(1.0, 1 + 2 ** -49, False), (0.0, 1e-300, False), (0.3, 0.3000001, False), (1e15, 1e15 + 1, False),
                     (0.1 + 0.2 - 0.3, 0.0, False), (1.0, 1 + 2 ** -50, True)]:
        assert proche(a, b) is ok
    # partition cohérente : < + = + > = nombre de valeurs numériques
    vals = [0.1 + 0.2, 0.3, 0.29999999999999993, 0.2, 0.4, 'x', None]
    cells = col(vals)
    n = [num(engine, f'=NB.SI(A1:A7;"{op}0,3")', cells) for op in ('<', '=', '>')]
    assert n == [1, 3, 1] and sum(n) == 5
    assert num(engine, '=NB.SI(A1:A7;">=0,3")', cells) == 4 and num(engine, '=NB.SI(A1:A7;"<=0,3")', cells) == 4


# ================================================================== P4 — erreurs ciblées
F = {'E1': '=1/0'}          # cellule en erreur #DIV/0! (DIVISION), référencée dans les plages


@pytest.mark.parametrize('formule,cellules,attendu', [
    ('=RECHERCHEX(2;A1:A3;B1:B3)', {'A1': 1, 'A2': 2, 'A3': '=E1', 'B1': 10, 'B2': 20, 'B3': 30}, 20),          # erreur après
    ('=RECHERCHEX(2;A1:A3;B1:B3)', {'A1': '=E1', 'A2': 2, 'A3': 3, 'B1': 10, 'B2': 20, 'B3': 30}, 'DIVISION'),  # erreur avant
    ('=RECHERCHEX(2;A1:A3;B1:B3)', {'A1': 1, 'A2': 2, 'A3': 3, 'B1': '=E1', 'B2': 20, 'B3': 30}, 20),          # retour non choisi
    ('=RECHERCHEX(2;A1:A3;B1:B3)', {'A1': 1, 'A2': 2, 'A3': 3, 'B1': 10, 'B2': '=E1', 'B3': 30}, 'DIVISION'),  # retour choisi
    ('=RECHERCHEX(E1;A1:A3;B1:B3)', {'A1': 1, 'A2': 2, 'A3': 3, 'B1': 10, 'B2': 20, 'B3': 30}, 'DIVISION'),    # clé en erreur
    ('=RECHERCHEX(2;A1:A4;B1:B4)', {'A1': 2, 'A2': '=E1', 'A3': 2, 'A4': 9, 'B1': 10, 'B2': 20, 'B3': 30, 'B4': 40}, 10),  # doublons
    ('=RECHERCHEX(7;A1:A3;B1:B3)', {'A1': 1, 'A2': '=E1', 'A3': 3, 'B1': 10, 'B2': 20, 'B3': 30}, 'DIVISION'),  # aucune corresp.
    ('=RECHERCHEX(7;A1:A3;B1:B3;0)', {'A1': 1, 'A2': '=E1', 'A3': 3, 'B1': 10, 'B2': 20, 'B3': 30}, 'DIVISION'),
    ('=RECHERCHEX(0,3;A1:A3;B1:B3)', {'A1': 0.1 + 0.2, 'A2': '=E1', 'A3': 9, 'B1': 10, 'B2': 20, 'B3': 30}, 'DIVISION'),  # proche puis erreur
    ('=EQUIV(2;A1:A3;0)', {'A1': 1, 'A2': 2, 'A3': '=E1'}, 2),
    ('=EQUIV(2;A1:A3;0)', {'A1': '=E1', 'A2': 2, 'A3': 3}, 'DIVISION'),
    ('=EQUIV(9;A1:A3;0)', {'A1': 1, 'A2': 2, 'A3': '=E1'}, 'DIVISION'),
    ('=EQUIV("b";A1:A3;0)', {'A1': 'a', 'A2': 'B', 'A3': '=E1'}, 2),
    ('=INDEX(A1:B2;1;2)', {'A1': '=E1', 'B1': 5, 'A2': 1, 'B2': 2}, 5),
    ('=INDEX(A1:B2;1;1)', {'A1': '=E1', 'B1': 5, 'A2': 1, 'B2': 2}, 'DIVISION'),
    ('=SOMME.SI(A1:A3;">1";B1:B3)', {'A1': 1, 'A2': 2, 'A3': 3, 'B1': '=E1', 'B2': 20, 'B3': 30}, 50),        # non additionnée
    ('=SOMME.SI(A1:A3;">1";B1:B3)', {'A1': 1, 'A2': 2, 'A3': 3, 'B1': 10, 'B2': '=E1', 'B3': 30}, 'DIVISION'),
    ('=SOMME.SI(A1:A3;">1";B1:B3)', {'A1': '=E1', 'A2': 2, 'A3': 3, 'B1': 10, 'B2': 20, 'B3': 30}, 'DIVISION'),  # critères
    ('=NB.SI(A1:A3;">1")', {'A1': 1, 'A2': 2, 'A3': '=E1'}, 'DIVISION'),                                         # tout compte
    ('=SOMME.SI(A1:A3;">1")', {'A1': 1, 'A2': 2, 'A3': '=E1'}, 'DIVISION'),
    ('=MEDIANE(A1:A3)', {'A1': 1, 'A2': 2, 'A3': '=E1'}, 'DIVISION'),                                           # agrégat
])
def test_p4_propagation_ciblee(engine, formule, cellules, attendu):
    formules = dict(F, Z1=formule, **{k: v for k, v in cellules.items() if isinstance(v, str) and v.startswith('=')})
    valeurs = {k: v for k, v in cellules.items() if not (isinstance(v, str) and v.startswith('='))}
    assert graphe(engine, formules, valeurs)['Z1'] == attendu


def test_p4_cycle_reste_un_cycle(engine):
    r = graphe(engine, {'A2': '=RECHERCHEX(1;A1:A3;B1:B3)'}, {'A1': 1, 'A3': 3, 'B1': 10, 'B2': 20, 'B3': 30})
    assert r['A2'] == 'CYCLE'


# ================================================================== P6 — usages courants
@pytest.mark.parametrize('expr,cells,valeurs', [
    ('=MEDIANE(A1;A2;A3)', col([9, 1, 4]), [9, 1, 4]),
    ('=MEDIANE(A1:A3;B1:B3)', dict(col([1, 2, 3]), **col([10, 20, None], 'B')), [1, 2, 3, 10, 20]),
    ('=MEDIANE(A1:A2;5;B1)', {'A1': 1, 'A2': 7, 'B1': 2}, [1, 7, 5, 2]),
    ('=MEDIANE(A1:A3;B1:B2)', dict(col([1, 'x', True]), B1=0.5, B2=''), [1, 0.5]),
])
def test_p6_mediane_plusieurs_arguments(engine, expr, cells, valeurs):
    assert num(engine, expr, cells) == float(statistics.median([Fraction(v) for v in valeurs]))


@pytest.mark.parametrize('expr,cells,valeurs', [
    ('=ECARTYPE.STANDARD(A1:A3;B1:B3)', dict(col([1, 2, 3]), **col([4, 5, 6], 'B')), [1, 2, 3, 4, 5, 6]),
    ('=ECARTYPE.STANDARD(A1;A2)', col([2, 4]), [2, 4]),
    ('=ECARTYPE.STANDARD(A1:A2;10;B1)', {'A1': 1, 'A2': None, 'B1': 3}, [1, 10, 3]),
])
def test_p6_ecartype_plusieurs_arguments(engine, expr, cells, valeurs):
    var = statistics.variance([Fraction(v) for v in valeurs])
    assert abs(num(engine, expr, cells) - math.sqrt(float(var))) <= 1e-13 * max(abs(v) for v in valeurs)


def test_p6_mediane_ecartype_erreurs_conservees(engine):
    assert err(engine, '=ECARTYPE.STANDARD(A1;A2)', {'A1': 1, 'A2': None}) == 'EMPTY'     # vide direct (§ 9.1)
    assert err(engine, '=ECARTYPE.STANDARD(A1:A2;B1)', {'A1': 1, 'A2': None, 'B1': 'x'}) == 'TYPE'
    assert err(engine, '=ECARTYPE.STANDARD(A1:A2;B1:B2)', dict(col([1, None]), B1=None, B2='y')) == 'DIVISION'   # n = 1
    assert err(engine, '=MEDIANE(A1:A2;B1:B2)', dict(col([None, 'x']), B1=None, B2='')) == 'EMPTY'
    assert err(engine, '=MEDIANE(A1:A2;B1)', {'A1': 1, 'A2': 2, 'B1': '3'}) == 'TYPE'


LIGNE = {'B1': 11, 'C1': 12, 'D1': 13, 'B2': 21, 'C2': 22, 'D2': 23}


@pytest.mark.parametrize('expr,attendu', [
    ('=INDEX(B1:D1;3)', 13), ('=INDEX(B1:D1;1)', 11), ('=INDEX(B1:D1;1;2)', 12), ('=INDEX(B1:B2;2)', 21),
    ('=INDEX(D1:B1;2)', 12), ('=INDEX(B1:B1;1)', 11),
    ('=INDEX(B1:D1;4)', 'REFERENCE'), ('=INDEX(B1:D1;0)', 'REFERENCE'), ('=INDEX(B1:D1;-1)', 'REFERENCE'),
    ('=INDEX(B1:D1;1,5)', 'TYPE'), ('=INDEX(B1:D2;2)', 'TYPE'), ('=INDEX(B1:D1;2;1)', 'REFERENCE'),
])
def test_p6_index_une_ligne(engine, expr, attendu):
    r = calc(engine, expr, LIGNE)
    assert (r['ok'] and r['value']['number'] == attendu) if isinstance(attendu, int) else (not r['ok'] and r['error']['kind'] == attendu), r


TEXTES = ['FUND_A', 'FUND_A', 'PEQUIN', 'P*Q', 'P?Q', 'P~Q', 'pXq', 'Q', '', None, 12, True, 'abc*', '?', 'a', 'é', 'É?']
JOKERS = ['*', 'P*', '*Q', 'P?Q', '?', '??', 'P~*Q', 'P~?Q', 'P~~Q', '*~*', 'p*q', '<>P*', '=P*', '*~?', 'é', 'É*', '???*',
          '=', '', '<>', '<>?', '*?*']


@pytest.mark.parametrize('c', JOKERS)
def test_p6_jokers_et_criteres_vides(engine, c):
    pred = critere(c)
    assert pred is not None
    n = len(TEXTES)
    cells = dict(col(TEXTES), **col(list(range(1, n + 1)), 'B'), C1=c)
    e = expr_critere(c)
    assert num(engine, f'=NB.SI(A1:A{n};{e})', cells) == sum(1 for v in TEXTES if pred(v))
    assert num(engine, f'=SOMME.SI(A1:A{n};{e};B1:B{n})', cells) == sum(i + 1 for i, v in enumerate(TEXTES) if pred(v))
    if c != '':
        assert num(engine, f'=NB.SI(A1:A{n};C1)', cells) == sum(1 for v in TEXTES if pred(v))   # même critère par référence


@pytest.mark.parametrize('c', ['~', 'P~', 'P~a', '>P*', '<a', '>', '<=', '1e3', '5%'])
def test_p6_criteres_toujours_refuses(engine, c):
    assert critere(c) is None or c in ('1e3', '5%')
    assert err(engine, '=NB.SI(A1:A2;C1)', {'A1': 'P~a', 'A2': 1, 'C1': c}) == 'TYPE'


# ================================================================== P7 — critères numériques et vides
CELLULES = [2, 2 + 2 ** -51, 3, 1, -2, 0, None, '', 'abc', 'Deux', True, False, 2.5]
NUMERIQUES = ['=2', '2', 2, '<>2', '>2', '<2', '>=2', '<=2', '<>', '=', '', '>0', '<>0', '=0', '<-1', '>=2,5', '<>-2']


@pytest.mark.parametrize('c', NUMERIQUES)
def test_p7_semantique_explicite(engine, c):
    pred = critere(c)
    n = len(CELLULES)
    cells = dict(col(CELLULES), **col([10 * (i + 1) for i in range(n)], 'B'), C1=c)
    e = expr_critere(c)
    attendu_nb = sum(1 for v in CELLULES if pred(v))
    attendu_somme = sum(Fraction(10 * (i + 1)) for i, v in enumerate(CELLULES) if pred(v))
    attendu_seul = sum(Fraction(v) for v in CELLULES if pred(v) and est_nombre(v))
    assert num(engine, f'=NB.SI(A1:A{n};{e})', cells) == attendu_nb
    assert num(engine, f'=SOMME.SI(A1:A{n};{e};B1:B{n})', cells) == float(attendu_somme)
    assert num(engine, f'=SOMME.SI(A1:A{n};{e})', cells) == float(attendu_seul)


@pytest.mark.parametrize('base', ['2', 'abc', '', '0'])
def test_p7_egal_et_different_sont_complementaires(engine, base):
    n = len(CELLULES)
    cells = col(CELLULES)
    assert num(engine, f'=NB.SI(A1:A{n};"={base}")', cells) + num(engine, f'=NB.SI(A1:A{n};"<>{base}")', cells) == n
    assert err(engine, f'=NB.SI(A1:A{n};C1)', dict(cells, C1=None)) == 'EMPTY'      # critère dans une cellule vide : C09


def test_p7_valeurs_a_la_main(engine):
    c = col([1, 2, None, 'x', True, ''])
    assert num(engine, '=NB.SI(A1:A6;"<>2")', c) == 5          # 1, vide, texte, booléen, chaîne vide : tous ≠ 2
    assert num(engine, '=NB.SI(A1:A6;">0")', c) == 2           # seulement des nombres
    assert num(engine, '=NB.SI(A1:A6;"<>")', c) == 4           # non vides : 1, 2, x, VRAI
    assert num(engine, '=NB.SI(A1:A6;"")', c) == 2 and num(engine, '=NB.SI(A1:A6;"=")', c) == 2   # null et "" : vides (§ 9.1)
    assert num(engine, '=SOMME.SI(A1:A6;"<>2";B1:B6)', dict(c, **col([1, 2, 4, 8, 16, 32], 'B'))) == 61
    # texte d'aspect numérique face à un critère numérique, y compris « <> » : #VALEUR! (C02, P8)
    for op in ('=2', '<>2', '>2', '<=2'):
        assert err(engine, f'=NB.SI(A1:A3;"{op}")', col([1, '2', 3])) == 'TYPE'
    assert num(engine, '=NB.SI(A1:A3;"<>abc")', col([1, '2', 'ABC'])) == 2   # critère texte : « 2 » reste un texte
