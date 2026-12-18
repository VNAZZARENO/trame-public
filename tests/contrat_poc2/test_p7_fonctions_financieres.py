"""P6-10 — fonctions financières : oracles INDÉPENDANTS (Python math / Decimal), jamais le moteur lui-même.

Réalisées (aucun arbitrage bloquant, SPEC § 16 ; signatures de la SPEC V2.1 § 9, alignées sur PERF(fin;début)) :
- RENDEMENT_LOG(fin;début) = ln(fin/début) ; fin et début strictement positifs, sinon #NOMBRE! (DOMAIN) ;
- VARIATION(fin;début) = fin − début, variation absolue dans l'unité des entrées (jamais divisée par début).
Les cinq fonctions hors Batch 10A attendent des arbitrages (A05, A06, A07, C04, C05, C07, C08, C10) : elles doivent rester
refusées (#NOM?) et ne jamais être calculées par une convention implicite."""
import math
from decimal import Decimal, getcontext

import pytest

getcontext().prec = 40
SCRIPTS = ['formula-preview', 'formula-functions', 'formula-preview-graph', 'calculation-contract', 'calculation-model',
           'table-data', 'period-return-preview', 'date-selection','period-performance']
NON_ARBITREES = ['SHARPE.X', 'CORRELATION.X', 'COVARIANCE.X', 'BETA.X', 'MOYENNE_PONDEREE.X']  # 10B : voisins inconnus ; nouvelles fonctions testees avec oracles.


@pytest.fixture(scope='module')
def engine(contrat):
    for name in SCRIPTS:
        contrat.add_script_tag(url='/static/js/atelier/' + name + '.js')
    return contrat


def calc(page, expr, cells=None):
    return page.evaluate('([e,c])=>DeckMaker.formulaPreview.calculate(e,r=>c[r.address],{functions:true})', [expr, cells or {}])


def num(page, expr, cells=None):
    r = calc(page, expr, cells)
    assert r['ok'], r
    return r['value']['number']


def ln_decimal(fin, debut):   # oracle haute précision : ln(fin) − ln(début) en Decimal à 40 chiffres
    return Decimal(repr(fin)).ln() - Decimal(repr(debut)).ln()


# ---------------------------------------------------------------- RENDEMENT_LOG
@pytest.mark.parametrize('fin,debut', [(105, 100), (95, 100), (100, 100), (200, 100), (50, 100), (1.0001, 1),
                                       (123.456, 98.765), (1e-300, 1e-300), (1e300, 1e-300), (1e-300, 1e300), (3, 7)])
def test_rendement_log_oracle_decimal(engine, fin, debut):
    got = num(engine, '=RENDEMENT_LOG(A1;A2)', {'A1': fin, 'A2': debut})
    attendu = ln_decimal(fin, debut)
    tol = max(Decimal('1e-15'), abs(attendu) * Decimal('1e-15'))
    assert abs(Decimal(repr(got)) - attendu) <= tol, (got, attendu)


def test_rendement_log_valeurs_a_la_main(engine):
    assert num(engine, '=RENDEMENT_LOG(100;100)') == 0
    assert abs(num(engine, '=RENDEMENT_LOG(200;100)') - 0.6931471805599453) < 1e-15        # ln 2
    assert abs(num(engine, '=RENDEMENT_LOG(50;100)') + 0.6931471805599453) < 1e-15         # −ln 2
    # ce n'est PAS un rendement simple : 105/100 → 0,04879…, pas 0,05
    r = num(engine, '=RENDEMENT_LOG(105;100)')
    assert abs(r - math.log(1.05)) < 1e-15 and abs(r - 0.05) > 1e-3
    # additivité des rendements log : ln(110/100) = ln(110/105) + ln(105/100)
    assert abs(num(engine, '=RENDEMENT_LOG(110;100)') - num(engine, '=RENDEMENT_LOG(110;105)+RENDEMENT_LOG(105;100)')) < 1e-15
    # cohérence avec PERF existante : exp(RENDEMENT_LOG) − 1 = PERF
    assert abs(math.exp(num(engine, '=RENDEMENT_LOG(105;100)')) - 1 - num(engine, '=PERF(105;100)')) < 1e-15


@pytest.mark.parametrize('expr,cells,kind', [
    ('=RENDEMENT_LOG(0;100)', {}, 'DOMAIN'), ('=RENDEMENT_LOG(100;0)', {}, 'DOMAIN'),
    ('=RENDEMENT_LOG(-5;100)', {}, 'DOMAIN'), ('=RENDEMENT_LOG(100;-5)', {}, 'DOMAIN'),
    ('=RENDEMENT_LOG(-5;-10)', {}, 'DOMAIN'),                        # ratio positif, mais prix négatifs : refusé
    ('=RENDEMENT_LOG(A1;100)', {'A1': None}, 'EMPTY'), ('=RENDEMENT_LOG(A1;100)', {'A1': ''}, 'EMPTY'),
    ('=RENDEMENT_LOG(A1;100)', {'A1': '105'}, 'TYPE'),                # texte d'aspect numérique : jamais converti
    ('=RENDEMENT_LOG(A1;100)', {'A1': True}, 'TYPE'),
    ('=RENDEMENT_LOG(A1:A2;100)', {'A1': 1, 'A2': 2}, 'TYPE'),          # plage : refusée
    ('=RENDEMENT_LOG(105)', {}, 'TYPE'), ('=RENDEMENT_LOG(105;100;1)', {}, 'TYPE'),
    ('=RENDEMENT_LOG(Z99;100)', {}, 'REFERENCE'),
])
def test_rendement_log_erreurs(engine, expr, cells, kind):
    r = calc(engine, expr, cells)
    assert not r['ok'] and r['error']['kind'] == kind, r


# ---------------------------------------------------------------- VARIATION
@pytest.mark.parametrize('fin,debut', [(105, 100), (95, 100), (100, 100), (0, 100), (100, 0), (-3, 2), (2, -3),
                                       (0.1, 0.2), (1234567.89, 1234567.88), (4.35, 4.1)])
def test_variation_oracle_decimal(engine, fin, debut):
    got = num(engine, '=VARIATION(A1;A2)', {'A1': fin, 'A2': debut})
    attendu = Decimal(repr(fin)) - Decimal(repr(debut))
    # une seule soustraction binaire : erreur ≤ ½ ulp du résultat (+ arrondi des entrées) ; tolérance 1e-15 relative
    assert abs(Decimal(repr(got)) - attendu) <= max(Decimal('1e-15') * max(abs(Decimal(repr(fin))), abs(Decimal(repr(debut)))), Decimal('1e-300'))


def test_variation_valeurs_a_la_main(engine):
    assert num(engine, '=VARIATION(105;100)') == 5                    # absolue : 5, pas 0,05
    assert num(engine, '=VARIATION(100;105)') == -5
    assert num(engine, '=VARIATION(100;0)') == 100                     # début nul autorisé : aucune division
    # unité conservée : une cellule en points (4,35 « % ») moins 4,10 donne 0,25 point, sans conversion par 100
    assert abs(num(engine, '=VARIATION(A1;A2)', {'A1': 4.35, 'A2': 4.1}) - 0.25) < 1e-14
    # (fin − début)/début = PERF ; deux chemins binaires différents : égalité à 1e-15 près, pas au bit près
    assert abs(num(engine, '=VARIATION(105;100)/100') - num(engine, '=PERF(105;100)')) < 1e-15


@pytest.mark.parametrize('expr,cells,kind', [
    ('=VARIATION(A1;100)', {'A1': None}, 'EMPTY'), ('=VARIATION(A1;100)', {'A1': '105'}, 'TYPE'),
    ('=VARIATION(A1;100)', {'A1': False}, 'TYPE'), ('=VARIATION(A1:A2;1)', {'A1': 1, 'A2': 2}, 'TYPE'),
    ('=VARIATION(1)', {}, 'TYPE'), ('=VARIATION(1;2;3)', {}, 'TYPE'),
    ('=VARIATION(1E308*10;1)', {}, 'SYNTAX'),
])
def test_variation_erreurs(engine, expr, cells, kind):
    r = calc(engine, expr, cells)
    assert not r['ok'], r
    if kind != 'SYNTAX':
        assert r['error']['kind'] == kind, r


def test_variation_resultat_non_fini_refuse(engine):
    r = calc(engine, '=VARIATION(A1;A2)', {'A1': 1.7e308, 'A2': -1.7e308})
    assert not r['ok'] and r['error']['kind'] == 'DOMAIN', r


# ---------------------------------------------------------------- composition et graphe
def test_composition_avec_les_fonctions_existantes(engine):
    cells = {'A1': 100, 'A2': 105, 'A3': 110}
    assert abs(num(engine, '=ARRONDI(RENDEMENT_LOG(A3;A1)*100;4)', cells) - 9.531) < 1e-12        # ln 1,1 = 0,0953101…
    assert num(engine, '=SI(VARIATION(A3;A2)>0;1;0)', cells) == 1
    assert num(engine, '=SIERREUR(RENDEMENT_LOG(0;A1);-1)', cells) == -1
    assert abs(num(engine, '=SOMME(VARIATION(A2;A1);VARIATION(A3;A2))', cells) - 10) < 1e-12


def test_dependances_et_recalcul_par_le_graphe(engine):
    r = engine.evaluate('''()=>DeckMaker.formulaPreviewGraph.calculate({B1:'=RENDEMENT_LOG(A2;A1)',B2:'=VARIATION(A2;A1)',B3:'=B1+B2'},
        r=>({A1:100,A2:200})[r.address],{functions:true})''')
    assert r['ok'], r
    assert abs(r['results']['B1']['value']['number'] - math.log(2)) < 1e-15 and r['results']['B2']['value']['number'] == 100
    assert abs(r['results']['B3']['value']['number'] - (100 + math.log(2))) < 1e-12
    assert set(r['dependencies']['B3']) >= {'B1', 'B2'}


@pytest.mark.parametrize('name', NON_ARBITREES)
def test_fonctions_non_arbitrees_restent_refusees(engine, name):
    r = calc(engine, '=' + name + '(1;2)')
    assert not r['ok'] and r['error']['kind'] == 'NAME', r
