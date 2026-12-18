"""P6-11 — 11 fonctions classiques : oracles INDÉPENDANTS (Python Fraction / Decimal / statistics / boucles écrites
ici), jamais le moteur TRAME pour fabriquer l'attendu.

Règles appliquées, toutes issues de la SPEC V2.1 (§ 9 n° 25 à 35, § 9.1 types, § 10.1 codes) et du cahier § 7.3 :
- MEDIANE(plage) : impair → centrale ; pair → moyenne des deux centrales ; aucun nombre → #DONNEE! (EMPTY).
- ECARTYPE.STANDARD(plage) : échantillon (n−1) ; n < 2 → #DIV/0! (DIVISION).
- RACINE(x) : x < 0 → #NOMBRE! ; PUISSANCE(x;n) : 0^0, base < 0 et n non entier, non fini → #NOMBRE! ;
  LN(x) : x ≤ 0 → #NOMBRE! ; EXP(x) : dépassement → #NOMBRE! (DOMAIN).
- NB.SI(plage;critère), SOMME.SI(plage;critère;[somme]) : grammaire fermée « [op] nombre » ou « [= ou <>] texte exact » ;
  jokers, critère vide, texte ordonné refusés (#VALEUR!) ; dimensions concordantes ; critères typés.
- RECHERCHEX(clé;recherche;retour;[absent]) : exacte, première occurrence, #N/A (NA) sans [absent].
- INDEX(plage;ligne;[colonne]) : indices à partir de 1, zéro ou dépassement → #REF! (REFERENCE), forme 1D/2D explicite.
- EQUIV(clé;plage;[mode]) : mode 0 seul, position à partir de 1, absent → #N/A.
Types § 9.1 : vide direct → #DONNEE!, texte direct → #VALEUR!, vide/texte/booléen ignorés dans une plage d'agrégat,
texte d'aspect numérique dans une plage → #VALEUR! (C02), erreurs propagées."""
import math
import statistics
from decimal import Decimal, getcontext
from fractions import Fraction

import pytest

getcontext().prec = 60
# Decimal(float) est la valeur EXACTE du double (Decimal(repr(x)) ne l'est pas : 5e-324 ≠ 4,94…e-324).
SCRIPTS = ['formula-preview', 'formula-functions', 'formula-preview-graph', 'calculation-contract', 'calculation-model',
           'table-data', 'period-return-preview', 'date-selection','period-performance']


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


def colonne(valeurs, col='A'):
    return {f'{col}{i + 1}': v for i, v in enumerate(valeurs)}


def ulps(got, exact):
    """Écart en ulp entre le double renvoyé et la valeur exacte (Decimal ou Fraction)."""
    return abs(Decimal(Fraction(got).numerator) / Decimal(Fraction(got).denominator) - Decimal(exact)) / Decimal(math.ulp(got) if got else 5e-324)


# ================================================================ MEDIANE
def mediane_oracle(xs):
    return statistics.median([Fraction(x) for x in xs])      # Fraction exacte : (a+b)/2 sans arrondi


@pytest.mark.parametrize('xs', [[1, 3, 9], [9, 1, 3], [1, 2, 3, 4], [5], [-2, 0, 3], [-5, -1], [0, 0, 0, 0],
                                [0.1, 0.2], [0.1, 0.7, 0.2, 0.3], [1e308, 1.5e308], [-1.7e308, -1.6e308], [1e-320, 3e-320, 2e-320],
                                [2.5, -2.5, 7, 7, 7, 1e15, -1e15], [3, 1, 2, 2, 1, 3]])
def test_mediane_oracle_fraction(engine, xs):
    got = num(engine, f'=MEDIANE(A1:A{len(xs)})', colonne(xs))
    assert got == float(mediane_oracle(xs)), (xs, got)       # tri + moitié d'une somme : correctement arrondi, égalité stricte


def test_mediane_a_la_main_et_types_de_plage(engine):
    assert num(engine, '=MEDIANE(A1:A3)', colonne([1, 3, 9])) == 3                     # exemple SPEC
    assert num(engine, '=MEDIANE(A1:A4)', colonne([1, 3, 9, 10])) == 6                 # pair : (3+9)/2
    # vides, texte, booléens ignorés dans la plage (§ 9.1) ; 2D lue entièrement
    assert num(engine, '=MEDIANE(A1:A6)', colonne([4, None, 'abc', True, '', 8])) == 6
    assert num(engine, '=MEDIANE(A1:B2)', {'A1': 1, 'B1': 100, 'A2': 50, 'B2': 2}) == 26
    assert num(engine, '=MEDIANE(7)') == 7 and num(engine, '=MEDIANE(A1)', {'A1': -4}) == -4


@pytest.mark.parametrize('expr,cells,kind', [
    ('=MEDIANE(A1:A3)', colonne([None, '', 'x']), 'EMPTY'),          # aucun nombre → #DONNEE!
    ('=MEDIANE(A1:A3)', colonne([1, '2', 3]), 'TYPE'),                # texte d'aspect numérique dans la plage (C02)
    ('=MEDIANE(A1:A2)', colonne([1, '4,5']), 'TYPE'),
    ('=MEDIANE(A1)', {'A1': None}, 'EMPTY'), ('=MEDIANE(A1)', {'A1': 'abc'}, 'TYPE'), ('=MEDIANE("3")', {}, 'TYPE'),
    ('=MEDIANE(VRAI)', {}, 'TYPE'),          # 02B (P6) : MEDIANE(A1:A2;A3) désormais accepté, testé dans test_p7_batch02b
    ('=MEDIANE()', {}, 'TYPE'), ('=MEDIANE(Z9:Z10)', {}, 'REFERENCE'), ('=MEDIANE(A1:A2)', {'A1': 1}, 'REFERENCE'),
])
def test_mediane_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


# ================================================================ ECARTYPE.STANDARD
def ecart_type_oracle(xs):
    var = statistics.variance([Fraction(x) for x in xs])     # n−1, exacte en Fraction
    return (Decimal(var.numerator) / Decimal(var.denominator)).sqrt()


@pytest.mark.parametrize('xs', [[1, 2, 3], [2, 4, 4, 4, 5, 5, 7, 9], [0, 0], [5, 5, 5], [0.1, 0.1, 0.1], [-1, 1],
                                [1e-3, 2e-3, 4e-3], [1e9 + 1, 1e9 + 2, 1e9 + 3], [1e200, -1e200], [1e308, 1.7e308, -1e308],
                                [1e-310, 3e-310], [100, 105, 98.5, 110.25, 101], list(range(1, 51)), [123456.789, -0.001, 42]])
def test_ecartype_standard_oracle_fraction(engine, xs):
    got = num(engine, f'=ECARTYPE.STANDARD(A1:A{len(xs)})', colonne(xs))
    attendu = ecart_type_oracle(xs)
    # Tolérance justifiée : deux passes compensées sur des valeurs mises à l'échelle par 2^k ; erreur ≲ quelques ulp
    # de max|x| ; borne 1e-13·max|x| (plus 1e-320 pour les sous-normaux), jamais un arrondi d'affichage.
    m = max(abs(Decimal(x)) for x in xs)
    assert abs(Decimal(got) - attendu) <= Decimal('1e-13') * m + Decimal('1e-320'), (xs, got, attendu)


def test_ecartype_standard_a_la_main(engine):
    assert num(engine, '=ECARTYPE.STANDARD(A1:A3)', colonne([1, 2, 3])) == 1           # exemple SPEC (n−1)
    assert num(engine, '=ECARTYPE.STANDARD(A1:A3)', colonne([5, 5, 5])) == 0
    assert num(engine, '=ECARTYPE.STANDARD(A1:A3)', colonne([0.1, 0.1, 0.1])) == 0     # constante : 0 exact, pas 1e-17
    # échantillon et non population : (2,4,4,4,5,5,7,9) → population 2, échantillon √(32/7)
    assert abs(num(engine, '=ECARTYPE.STANDARD(A1:A8)', colonne([2, 4, 4, 4, 5, 5, 7, 9])) - math.sqrt(32 / 7)) < 1e-15
    assert num(engine, '=ECARTYPE.STANDARD(A1:A5)', colonne([1, None, 'x', False, 3])) == math.sqrt(2)  # vides/texte/booléens ignorés


@pytest.mark.parametrize('expr,cells,kind', [
    ('=ECARTYPE.STANDARD(A1:A3)', colonne([4, None, 'x']), 'DIVISION'),   # n = 1
    ('=ECARTYPE.STANDARD(A1:A2)', colonne([None, None]), 'DIVISION'),     # n = 0
    ('=ECARTYPE.STANDARD(7)', {}, 'DIVISION'),
    ('=ECARTYPE.STANDARD(A1:A3)', colonne([1, '2', 3]), 'TYPE'),
    # 02B (P6) : ECARTYPE.STANDARD(A1:A2;A3:A4) désormais accepté, testé dans test_p7_batch02b
    ('=ECARTYPE.STANDARD(A1:A2)', colonne([1.7e308, -1.7e308]), 'DOMAIN'),  # écart-type réel 2,4e308 : non fini
])
def test_ecartype_standard_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


# ================================================================ RACINE, LN, EXP
@pytest.mark.parametrize('x', [0, 1, 2, 9, 25, 0.25, 1e-300, 5e-324, 1e308, 1.7976931348623157e308, 123.456, 1e16 + 2])
def test_racine_oracle_decimal(engine, x):
    got = num(engine, '=RACINE(A1)', {'A1': x})
    assert got == 0 if x == 0 else ulps(got, Decimal(x).sqrt()) <= Decimal('0.5')   # IEEE : correctement arrondie


@pytest.mark.parametrize('x', [1, 2, 10, 0.5, 1e-300, 5e-324, 1e308, 1.7976931348623157e308, 1.0000000001, 0.9999999999])
def test_ln_oracle_decimal(engine, x):
    got = num(engine, '=LN(A1)', {'A1': x})
    assert got == 0 if x == 1 else ulps(got, Decimal(x).ln()) <= 1     # Math.log : < 1 ulp (fdlibm)


@pytest.mark.parametrize('x', [0, 1, -1, 0.5, 10, -10, 700, 709.78, -700, -745, 1e-10, -1e-10])
def test_exp_oracle_decimal(engine, x):
    got = num(engine, '=EXP(A1)', {'A1': x})
    exact = Decimal(x).exp()
    if exact < Decimal('2.2250738585072014e-308'):     # zone sous-normale : écart absolu ≤ 1 ulp sous-normal
        assert abs(Decimal(got) - exact) <= Decimal('5e-324'), (x, got)
    else:
        assert ulps(got, exact) <= 1, (x, got)


def test_racine_ln_exp_a_la_main(engine):
    assert num(engine, '=RACINE(9)') == 3 and num(engine, '=RACINE(25)') == 5 and num(engine, '=RACINE(0)') == 0
    assert num(engine, '=LN(1)') == 0 and num(engine, '=EXP(0)') == 1
    assert num(engine, '=EXP(1)') == math.e and abs(num(engine, '=LN(EXP(1))') - 1) <= 2.3e-16
    assert num(engine, '=EXP(-1000)') == 0                       # sous-dépassement : 0 fini, comme Excel ; documenté
    r = calc(engine, '=RACINE(A1)', {'A1': -0.0})                # −0 rendu 0 (aucun « −0 » affiché)
    assert r['ok'] and r['value']['number'] == 0
    assert engine.evaluate('()=>Object.is(DeckMaker.formulaPreview.calculate("=RACINE(A1)",()=>-0,{functions:true}).value.number,0)')
    assert num(engine, '=ln(1)') == 0 and num(engine, '=Racine(4)') == 2    # noms insensibles à la casse (A02)


@pytest.mark.parametrize('expr,cells,kind', [
    ('=RACINE(-1)', {}, 'DOMAIN'), ('=RACINE(A1)', {'A1': -1e-300}, 'DOMAIN'),
    ('=LN(0)', {}, 'DOMAIN'), ('=LN(-1)', {}, 'DOMAIN'), ('=LN(A1)', {'A1': -5e-324}, 'DOMAIN'),
    ('=EXP(710)', {}, 'DOMAIN'), ('=EXP(A1)', {'A1': 1e308}, 'DOMAIN'),
    ('=RACINE(A1)', {'A1': None}, 'EMPTY'), ('=LN(A1)', {'A1': ''}, 'EMPTY'), ('=EXP(A1)', {'A1': None}, 'EMPTY'),
    ('=RACINE(A1)', {'A1': '9'}, 'TYPE'), ('=LN("10")', {}, 'TYPE'), ('=EXP(A1)', {'A1': 'abc'}, 'TYPE'),
    ('=RACINE(VRAI)', {}, 'TYPE'), ('=LN(A1)', {'A1': True}, 'TYPE'),
    ('=RACINE(A1:A2)', colonne([4, 9]), 'TYPE'), ('=EXP(A1:A2)', colonne([1, 2]), 'TYPE'),
    ('=RACINE()', {}, 'TYPE'), ('=RACINE(4;2)', {}, 'TYPE'), ('=LN(1;2)', {}, 'TYPE'), ('=EXP()', {}, 'TYPE'),
    ('=RACINE(Z99)', {}, 'REFERENCE'),
])
def test_racine_ln_exp_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


# ================================================================ PUISSANCE
@pytest.mark.parametrize('x,n', [(2, 3), (2, 10), (2, -1), (2, -3), (-2, 3), (-2, 2), (-2, -3), (10, 0), (-7, 0), (0, 5),
                                 (9, 0.5), (8, 1 / 3), (1.5, 2.5), (1.0000001, 1e7), (1.0000001, 12345678.5), (10, 308), (2, -1074), (0.5, 1074),
                                 (123.456, 7), (1e-5, -20)])
def test_puissance_oracle(engine, x, n):
    got = num(engine, '=PUISSANCE(A1;A2)', {'A1': x, 'A2': n})
    if float(n).is_integer() and abs(n) <= 2000:
        exact = Fraction(x) ** int(n)                            # exact en Fraction pour un exposant entier
        exact = Decimal(exact.numerator) / Decimal(exact.denominator)
    else:
        exact = Decimal(x) ** Decimal(n)             # base > 0 ici ; Decimal à 60 chiffres
    if exact == 0 or abs(exact) < Decimal('2.2250738585072014e-308'):
        assert abs(Decimal(got) - exact) <= Decimal('5e-324'), (x, n, got)
    else:
        # Math.pow n'est pas garanti correctement arrondi : ≤ 2 ulp (fdlibm < 1 ulp observé), jamais un arrondi d'affichage
        assert ulps(got, exact) <= 2, (x, n, got, exact)


def test_puissance_a_la_main(engine):
    assert num(engine, '=PUISSANCE(2;3)') == 8 and num(engine, '=PUISSANCE(-2;3)') == -8
    assert num(engine, '=PUISSANCE(9;0,5)') == 3 and num(engine, '=PUISSANCE(2;-2)') == 0.25
    assert num(engine, '=PUISSANCE(0;3)') == 0 and num(engine, '=PUISSANCE(5;0)') == 1
    assert num(engine, '=PUISSANCE(2;3)') == num(engine, '=2^3')                       # cohérente avec l'opérateur ^
    assert num(engine, '=PUISSANCE(A1;2)', {'A1': -0.0}) == 0
    assert num(engine, '=PUISSANCE(A1;A2)', {'A1': -0.5, 'A2': 1e20}) == 0          # sous-dépassement : 0 fini


@pytest.mark.parametrize('expr,cells,kind', [
    ('=PUISSANCE(0;0)', {}, 'DOMAIN'),                           # 0^0 refusé (SPEC)
    ('=PUISSANCE(-8;A1)', {'A1': 1 / 3}, 'DOMAIN'),              # base négative, exposant non entier
    ('=PUISSANCE(-2;0,5)', {}, 'DOMAIN'),
    ('=PUISSANCE(0;-1)', {}, 'DOMAIN'),                          # 1/0 non fini → #NOMBRE! (SPEC), Excel : #DIV/0!
    ('=PUISSANCE(10;309)', {}, 'DOMAIN'), ('=PUISSANCE(-10;309)', {}, 'DOMAIN'), ('=PUISSANCE(2;1024)', {}, 'DOMAIN'),
    ('=PUISSANCE(A1;2)', {'A1': None}, 'EMPTY'), ('=PUISSANCE(2;A1)', {'A1': ''}, 'EMPTY'),
    ('=PUISSANCE("2";3)', {}, 'TYPE'), ('=PUISSANCE(2;A1)', {'A1': '3'}, 'TYPE'), ('=PUISSANCE(VRAI;2)', {}, 'TYPE'),
    ('=PUISSANCE(A1:A2;2)', colonne([1, 2]), 'TYPE'), ('=PUISSANCE(2)', {}, 'TYPE'), ('=PUISSANCE(2;3;4)', {}, 'TYPE'),
])
def test_puissance_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


# ================================================================ NB.SI et SOMME.SI
def critere_oracle(c):
    """Oracle indépendant de la grammaire SPEC n° 31 : renvoie (op, type, valeur) ou None si le critère est refusé."""
    if isinstance(c, bool):
        return None
    if isinstance(c, (int, float)):
        return ('=', 'n', c)
    op = next((o for o in ('<=', '>=', '<>', '<', '>', '=') if c.startswith(o)), '')
    reste = c[len(op):]
    op = op or '='
    s = reste[1:] if reste[:1] in '+-' and reste else reste
    entier, _, dec = s.replace(',', '.').partition('.')
    if s and s.count(',') + s.count('.') <= 1 and (entier.isdigit() or entier == '') and (dec.isdigit() or (dec == '' and '.' not in s.replace(',', '.'))) and (entier or dec) and all(ch in '0123456789.,' for ch in s):
        return (op, 'n', float(reste.replace(',', '.')))
    if reste == '' or any(ch in reste for ch in '*?~') or op not in ('=', '<>'):
        return None
    return (op, 't', reste)


def correspond(crit, v):
    op, typ, x = crit
    if typ == 'n':
        nombre = isinstance(v, (int, float)) and not isinstance(v, bool)
        if op in ('=', '<>'):                                   # 02B (P7) : complément sur toute la plage
            return (nombre and v == x) == (op == '=')           # (aucune valeur proche dans PLAGE : P2 testé en 02B)
        if not nombre:
            return False
        return {'>': v > x, '<': v < x, '>=': v >= x, '<=': v <= x}[op]
    # 02B (P1, P7) : texte sans casse ; « = » et « <> » complémentaires sur toute la plage (vides, textes, booléens)
    eq = isinstance(v, str) and v != '' and v.lower() == x.lower()
    return eq if op == '=' else not eq


PLAGE = [1, 2, 3, -4, 0, 2.5, None, '', 'FUND_A', 'FUND_A', 'ABC', True, 2]
SOMMES = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130]
CRITERES = ['>1', '<1', '>=2', '<=0', '=2', '2', '<>2', '>-4,5', '>-4.5', '2,5', '+3', '=FUND_A', 'FUND_A', 'FUND_A', '<>FUND_A',
            '<>ABC', 'XYZ', '>0', '<>0', 0, 2, -4, 2.5]


@pytest.mark.parametrize('critere', CRITERES)
def test_nb_si_et_somme_si_oracle(engine, critere):
    crit = critere_oracle(critere)
    assert crit is not None, critere
    cells = dict(colonne(PLAGE, 'A'), **colonne(SOMMES, 'B'), C1=critere)
    n = len(PLAGE)
    attendu_nb = sum(1 for v in PLAGE if correspond(crit, v))
    attendu_somme = sum(Fraction(b) for v, b in zip(PLAGE, SOMMES) if correspond(crit, v))
    attendu_seul = sum(Fraction(v) for v in PLAGE if correspond(crit, v) and isinstance(v, (int, float)) and not isinstance(v, bool))
    assert num(engine, f'=NB.SI(A1:A{n};C1)', cells) == attendu_nb
    assert num(engine, f'=SOMME.SI(A1:A{n};C1;B1:B{n})', cells) == float(attendu_somme)
    assert num(engine, f'=SOMME.SI(A1:A{n};C1)', cells) == float(attendu_seul)


def test_nb_si_somme_si_a_la_main(engine):
    c = colonne([1, 2, 3])
    assert num(engine, '=NB.SI(A1:A3;">1")', c) == 2 and num(engine, '=SOMME.SI(A1:A3;">1")', c) == 5    # exemples SPEC
    assert num(engine, '=SOMME.SI(A1:A3;">0";B1:B3)', dict(c, B1=10, B2=20, B3=30)) == 60
    assert num(engine, '=NB.SI(A1:A3;">9")', c) == 0 and num(engine, '=SOMME.SI(A1:A3;">9")', c) == 0   # aucune → 0
    assert num(engine, '=NB.SI(A1:B2;"FUND_A")', {'A1': 'FUND_A', 'B1': 'FUND_A', 'A2': 'FUND_A', 'B2': 1}) == 3   # 2D ; sans casse (02B, P1)
    assert num(engine, '=NB.SI(A1:A3;2)', c) == 1 and num(engine, '=NB.SI(A1:A3;A2)', c) == 1           # critère nombre/réf.
    # critères typés : « <>2 » ne compte que les nombres ≠ 2 (vides, textes, booléens exclus)
    assert num(engine, '=NB.SI(A1:A5;"<>2")', colonne([1, 2, None, 'x', True])) == 4      # 02B (P7) : complément de « =2 »
    # sommes : vides, textes et booléens d'une plage à additionner ignorés (§ 9.1)
    assert num(engine, '=SOMME.SI(A1:A4;">0";B1:B4)', dict(colonne([1, 1, 1, 1]), B1=5, B2=None, B3='x', B4=True)) == 5
    assert num(engine, '=SOMME.SI(A1:A3;">0")', colonne([0.1, 0.2, 0.3])) == 0.6        # somme compensée (Kahan)


@pytest.mark.parametrize('expr,cells,kind', [
    # 02B (P6) : jokers * ? ~ et critères vides "" "=" "<>" désormais acceptés, testés dans test_p7_batch02b
    ('=NB.SI(A1:A3;"P~a")', colonne(['P~a', 1, 2]), 'TYPE'), ('=NB.SI(A1:A3;">")', colonne([1, None, 3]), 'TYPE'),
    ('=NB.SI(A1:A3;">abc")', colonne(['b', 'a', 1]), 'TYPE'),                       # texte ordonné : non spécifié
    ('=NB.SI(A1:A3;"> 1")', colonne([1, 2, 3]), 'TYPE'),                            # espace : texte ordonné, refusé
    ('=NB.SI(A1:A3;"1e3")', colonne([1, 2, 3]), 'TYPE'), ('=NB.SI(A1:A3;"5%")', colonne([1, 2, 3]), 'TYPE'),
    ('=NB.SI(A1:A3;"1.000,5")', colonne([1, 2, 3]), 'TYPE'),                       # aspect numérique hors grammaire : refusé
    ('=NB.SI(A1:A3;VRAI)', colonne([1, 2, 3]), 'TYPE'),
    ('=NB.SI(A1:A3;">1")', colonne([1, '2', 3]), 'TYPE'),                           # C02 : texte numérique face à un nombre
    ('=SOMME.SI(A1:A3;">0";B1:B3)', dict(colonne([1, 1, 1]), B1=1, B2='2', B3=3), 'TYPE'),
    ('=SOMME.SI(A1:A3;">0";B1:B2)', dict(colonne([1, 1, 1]), B1=1, B2=2), 'TYPE'),  # dimensions concordantes
    ('=SOMME.SI(A1:A2;">0";B1:C1)', dict(colonne([1, 1]), B1=1, C1=2), 'TYPE'),
    ('=NB.SI(A1;">0")', {'A1': 1}, 'TYPE'), ('=SOMME.SI(5;">0")', {}, 'TYPE'),       # plage A1 obligatoire
    ('=NB.SI(A1:A2;C1)', dict(colonne([1, 2]), C1=None), 'EMPTY'),
    ('=NB.SI(A1:A2)', colonne([1, 2]), 'TYPE'), ('=NB.SI(A1:A2;1;B1:B2)', colonne([1, 2]), 'TYPE'),
    ('=SOMME.SI(A1:A2)', colonne([1, 2]), 'TYPE'), ('=SOMME.SI(A1:A2;1;B1:B2;4)', colonne([1, 2]), 'TYPE'),
    ('=NB.SI(A1:A2;">0")', {'A1': 1}, 'REFERENCE'),
    ('=SOMME.SI(A1:A2;">0")', colonne([1.7e308, 1.7e308]), 'DOMAIN'),
])
def test_nb_si_somme_si_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


def test_nb_si_texte_numerique_avec_critere_texte_compare_comme_texte(engine):
    # critère TEXTE : les textes d'aspect numérique restent des textes comparés à l'identique (codes « 0001 »)
    assert num(engine, '=NB.SI(A1:A3;"<>FUND_A")', colonne(['0001', 'FUND_A', 5])) == 2   # 02B (P7) : 5 est aussi ≠ FUND_A


# ================================================================ RECHERCHEX, EQUIV, INDEX
CLES = ['FUND_A', 'ABC', 7, 'FUND_A', 7, None, 2.5, 'ABC', -1, True]
RETOURS = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000]


def premiere_position(cle, valeurs):     # oracle : première occurrence, même type, égalité stricte
    for i, v in enumerate(valeurs):
        if type(v) is type(cle) and (v.lower() == cle.lower() if isinstance(v, str) else v == cle):   # 02B (P1)
            return i
    return None


@pytest.mark.parametrize('cle', ['FUND_A', 'ABC', 7, 'FUND_A', 2.5, -1, 'absent', 99, 'FUND_A'])
def test_recherchex_equiv_oracle(engine, cle):
    n = len(CLES)
    cells = dict(colonne(CLES, 'A'), **colonne(RETOURS, 'B'), C1=cle)
    i = premiere_position(cle, CLES)
    if i is None:
        assert err(engine, f'=RECHERCHEX(C1;A1:A{n};B1:B{n})', cells) == 'NA'
        assert err(engine, f'=EQUIV(C1;A1:A{n};0)', cells) == 'NA'
        assert num(engine, f'=RECHERCHEX(C1;A1:A{n};B1:B{n};-1)', cells) == -1
        assert num(engine, f'=RECHERCHEX(C1;A1:A{n};B1:B{n};"absent")', cells) == 'absent'
    else:
        assert num(engine, f'=RECHERCHEX(C1;A1:A{n};B1:B{n})', cells) == RETOURS[i]
        assert num(engine, f'=EQUIV(C1;A1:A{n};0)', cells) == i + 1
        assert num(engine, f'=EQUIV(C1;A1:A{n})', cells) == i + 1          # mode 0 par défaut


def test_recherche_a_la_main(engine):
    ligne = {'A1': 'x', 'B1': 'FUND_A', 'C1': 'y', 'A2': 1, 'B2': 2, 'C2': 3}
    assert num(engine, '=RECHERCHEX("FUND_A";A1:C1;A2:C2)', ligne) == 2                 # plages horizontales
    assert num(engine, '=EQUIV("FUND_A";A1:C1;0)', ligne) == 2
    assert num(engine, '=RECHERCHEX(2;A2:C2;A1:C1)', ligne) == 'FUND_A'                 # retour texte conservé
    assert num(engine, '=RECHERCHEX(7;A1:A3;B1:B3)', dict(colonne([7, 7, 7]), **colonne([1, 2, 3], 'B'))) == 1   # doublons
    assert num(engine, '=RECHERCHEX(5;A1:A2;B1:B2;SI(1=1;8;1/0))', dict(colonne([1, 2]), B1=1, B2=2)) == 8
    assert num(engine, '=RECHERCHEX(1;A1:A2;B1:B2;1/0)', dict(colonne([1, 2]), B1=1, B2=2)) == 1   # [absent] paresseux
    assert num(engine, '=RECHERCHEX(0,1;A1:A2;B1:B2)', dict(colonne([0.1, 0.2]), B1=1, B2=2)) == 1   # décimale « , »


@pytest.mark.parametrize('expr,cells,kind', [
    ('=RECHERCHEX(9;A1:A2;B1:B2)', dict(colonne([1, 2]), B1=1, B2=2), 'NA'),
    ('=RECHERCHEX(1;A1:A2;B1:B2)', dict(colonne([1, 2]), B1=None, B2=2), 'EMPTY'),   # retour vide → #DONNEE!
    ('=RECHERCHEX(A3;A1:A2;B1:B2)', dict(colonne([1, 2, None]), B1=1, B2=2), 'EMPTY'),  # clé vide
    ('=RECHERCHEX("";A1:A2;B1:B2)', dict(colonne([1, None]), B1=1, B2=2), 'EMPTY'),
    ('=RECHERCHEX(VRAI;A1:A2;B1:B2)', dict(colonne([True, 2]), B1=1, B2=2), 'TYPE'),  # clé booléenne
    ('=RECHERCHEX(2;A1:A2;B1:B2)', dict(colonne(['2', 2]), B1=1, B2=2), 'TYPE'),       # C02 : jamais « 2 » = 2 en silence
    ('=RECHERCHEX("2";A1:A2;B1:B2)', dict(colonne(['2', 2]), B1=1, B2=2), 'TYPE'),
    ('=RECHERCHEX(1;A1:B2;C1:D2)', {'A1': 1, 'B1': 2, 'A2': 3, 'B2': 4, 'C1': 1, 'D1': 1, 'C2': 1, 'D2': 1}, 'TYPE'),  # 2D
    ('=RECHERCHEX(1;A1:A3;B1:B2)', dict(colonne([1, 2, 3]), B1=1, B2=2), 'TYPE'),     # dimensions incompatibles
    ('=RECHERCHEX(1;A1:A2;B1:C1)', dict(colonne([1, 2]), B1=1, C1=2), 'TYPE'),
    ('=RECHERCHEX(1;A1;B1)', {'A1': 1, 'B1': 2}, 'TYPE'),                            # plages A1 obligatoires
    ('=RECHERCHEX(1;A1:A2)', colonne([1, 2]), 'TYPE'), ('=RECHERCHEX(1;A1:A2;B1:B2;0;0)', dict(colonne([1, 2]), B1=1, B2=2), 'TYPE'),
    ('=RECHERCHEX(1;A1:A2;B1:B2)', dict(colonne([1, 2]), B1=1), 'REFERENCE'),
    ('=EQUIV(9;A1:A2;0)', colonne([1, 2]), 'NA'), ('=EQUIV(1;A1:A2;1)', colonne([1, 2]), 'TYPE'),     # mode 0 seul
    ('=EQUIV(1;A1:A2;-1)', colonne([1, 2]), 'TYPE'), ('=EQUIV(1;A1:A2;"0")', colonne([1, 2]), 'TYPE'),
    ('=EQUIV(1;A1:A2;A3)', colonne([1, 2, None]), 'EMPTY'),
    ('=EQUIV(1;A1:B2;0)', {'A1': 1, 'B1': 2, 'A2': 3, 'B2': 4}, 'TYPE'), ('=EQUIV(1;A1;0)', {'A1': 1}, 'TYPE'),
    ('=EQUIV(1)', {}, 'TYPE'), ('=EQUIV(1;A1:A2;0;0)', colonne([1, 2]), 'TYPE'),
])
def test_recherchex_equiv_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


GRILLE = {f'{c}{r}': (r * 10 + i) for r in range(1, 5) for i, c in enumerate('BCD', 1)}   # B1:D4 : 11 12 13 / 21 22 23 …


@pytest.mark.parametrize('ligne,col', [(1, 1), (1, 3), (3, 2), (4, 3), (2, 1)])
def test_index_oracle(engine, ligne, col):
    attendu = GRILLE[f'{"BCD"[col - 1]}{ligne}']                 # oracle : lecture directe du dictionnaire
    assert num(engine, f'=INDEX(B1:D4;{ligne};{col})', GRILLE) == attendu
    assert num(engine, f'=INDEX(D4:B1;{ligne};{col})', GRILLE) == attendu    # plage saisie à l'envers : même rectangle


def test_index_a_la_main(engine):
    assert num(engine, '=INDEX(B1:D4;3;2)', GRILLE) == 32                       # exemple du cahier : B2:D10;3;2 → C
    assert num(engine, '=INDEX(B1:B4;2)', GRILLE) == 21                         # colonne seule : 1D explicite
    assert num(engine, '=INDEX(B1:D1;1;3)', GRILLE) == 13                       # ligne seule : colonne explicite
    assert num(engine, '=INDEX(A1:A2;2)', {'A1': 'x', 'A2': 'FUND_A'}) == 'FUND_A'
    assert num(engine, '=INDEX(B1:D4;EQUIV(31;B1:B4;0);3)', GRILLE) == 33       # INDEX/EQUIV composées
    assert num(engine, '=INDEX(B1:D4;A9;2)', dict(GRILLE, A9=2)) == 22


@pytest.mark.parametrize('expr,cells,kind', [
    ('=INDEX(B1:D4;0;1)', GRILLE, 'REFERENCE'), ('=INDEX(B1:D4;1;0)', GRILLE, 'REFERENCE'),
    ('=INDEX(B1:D4;5;1)', GRILLE, 'REFERENCE'), ('=INDEX(B1:D4;1;4)', GRILLE, 'REFERENCE'),
    ('=INDEX(B1:D4;-1;1)', GRILLE, 'REFERENCE'), ('=INDEX(B1:B4;5)', GRILLE, 'REFERENCE'),
    ('=INDEX(B1:D4;1,5;1)', GRILLE, 'TYPE'),                                    # indice non entier : jamais tronqué
    ('=INDEX(B1:D4;2)', GRILLE, 'TYPE'),                                        # 2D sans colonne : forme explicite
    # 02B (P6) : INDEX(B1:D1;2) désormais = C1, testé dans test_p7_batch02b
    ('=INDEX(B1:D4;"1";1)', GRILLE, 'TYPE'), ('=INDEX(B1:D4;VRAI;1)', GRILLE, 'TYPE'),
    ('=INDEX(B1:D4;A9;1)', dict(GRILLE, A9=None), 'EMPTY'),
    ('=INDEX(A1:A2;1)', {'A1': None, 'A2': 1}, 'EMPTY'),                        # cellule renvoyée vide → #DONNEE!
    ('=INDEX(B1;1;1)', GRILLE, 'TYPE'), ('=INDEX(B1:D4)', GRILLE, 'TYPE'), ('=INDEX(B1:D4;1;1;1)', GRILLE, 'TYPE'),
    ('=INDEX(B1:D5;1;1)', GRILLE, 'REFERENCE'),                                 # référence inexistante dans la plage
])
def test_index_erreurs(engine, expr, cells, kind):
    assert err(engine, expr, cells) == kind


# ================================================================ graphe, cascades, cycles, codes, compatibilité
def graphe(page, formules, cellules):
    return page.evaluate('([f,c])=>DeckMaker.formulaPreviewGraph.calculate(f,r=>c[r.address],{functions:true})', [formules, cellules])


def test_cascade_et_dependances(engine):
    r = graphe(engine, {'C1': '=MEDIANE(A1:A4)', 'C2': '=ECARTYPE.STANDARD(A1:A4)', 'C3': '=PUISSANCE(C1;2)+RACINE(C2*C2)',
                        'C4': '=NB.SI(A1:A4;">2")+SOMME.SI(A1:A4;">2";B1:B4)', 'C5': '=RECHERCHEX(C1;A1:A4;B1:B4;0)',
                        'C6': '=INDEX(A1:B4;EQUIV(4;A1:A4;0);2)', 'C7': '=LN(EXP(C1))'},
               dict(colonne([1, 2, 4, 5]), **colonne([10, 20, 30, 40], 'B')))
    assert r['ok'], r
    v = {k: x['value']['number'] for k, x in r['results'].items()}
    sd = float(ecart_type_oracle([1, 2, 4, 5]))
    assert v['C1'] == 3 and abs(v['C2'] - sd) < 1e-15 and abs(v['C3'] - (9 + sd)) < 1e-14
    assert v['C4'] == 2 + 70 and v['C5'] == 0 and v['C6'] == 30 and abs(v['C7'] - 3) <= 4.5e-16
    assert set(r['dependencies']['C3']) == {'C1', 'C2'} and set(r['dependencies']['C6']) >= {'A1', 'B4'}


def test_cycle_et_propagation_d_erreur(engine):
    r = graphe(engine, {'A1': '=MEDIANE(A1:A3)', 'B1': '=INDEX(B1:B2;2)', 'C1': '=RACINE(-1)', 'C2': '=SOMME.SI(C1:C1;">0")'},
               {'A2': 1, 'A3': 2, 'B2': 5})
    res = r['results']
    assert res['A1']['error']['kind'] == 'CYCLE' and res['B1']['error']['kind'] == 'CYCLE'   # cycle par plage
    assert res['C1']['error']['kind'] == 'DOMAIN' and res['C2']['error']['kind'] == 'DOMAIN'  # erreur propagée par la plage


def test_codes_d_erreur_et_recalcul_du_modele(engine):
    codes = engine.evaluate('()=>DeckMaker.calculationModel.codes')
    assert codes['NA'] == '#N/A' and codes['DOMAIN'] == '#NOMBRE!' and codes['EMPTY'] == '#DONNEE!'
    assert codes['REFERENCE'] == '#REF!' and codes['DIVISION'] == '#DIV/0!' and codes['TYPE'] == '#VALEUR!'


def test_noms_avec_point_n_alterent_pas_les_references(engine):
    p = engine.evaluate('e=>DeckMaker.formulaPreview.parse(e,{functions:true})', '=ECARTYPE.STANDARD(A1:B2)+NB.SI($A$1:A3;">0")')
    assert p['ok'] and p['value']['left']['name'] == 'ECARTYPE.STANDARD' and p['value']['right']['name'] == 'NB.SI'
    assert p['value']['right']['args'][0]['first'] == {'kind': 'ref', 'row': 0, 'col': 0, 'absoluteColumn': True, 'absoluteRow': True}
    assert err(engine, '=ECARTYPE(A1:A2)', colonne([1, 2])) == 'NAME'          # nom voisin inconnu : #NOM?
    assert err(engine, '=ECARTYPE.STANDARD.X(A1:A2)', colonne([1, 2])) == 'NAME'
    assert err(engine, '=NB.SI.ENS(A1:A2;1)', colonne([1, 2])) == 'NAME'
    assert err(engine, '=CONSTRUCTOR(1)') == 'NAME' and err(engine, '=__PROTO__(1)') == 'NAME'


def test_fonctions_existantes_inchangees(engine):
    c = colonne([1, 2, 3])
    assert num(engine, '=SOMME(A1:A3)', c) == 6 and num(engine, '=MOYENNE(A1:A3)', c) == 2
    assert num(engine, '=NB(A1:A4)', dict(c, A4='x')) == 3 and err(engine, '=SOMME(A1:A2)', colonne([1, '2'])) == 'TYPE'
    assert abs(num(engine, '=RENDEMENT_LOG(105;100)') - math.log(1.05)) < 1e-15 and num(engine, '=VARIATION(105;100)') == 5
    assert num(engine, '=A1+A2', {'A1': 10, 'A2': 10}) == 20
    for nom in ['SHARPE.X', 'BETA.X']:  # 10B : noms voisins inconnus ; nouvelles fonctions testees avec oracles.
        assert err(engine, '=' + nom + '(1;2)') == 'NAME'
