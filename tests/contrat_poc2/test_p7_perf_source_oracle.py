"""P6-09E — PERF_SOURCE : oracle INDÉPENDANT du calculateur TRAME sur des historiques synthétiques complets.

L'oracle Python ci-dessous réimplémente le contrat A04 (approuvé le 03/11, décision « Performances : liaisons
DataLoader avec observations de début et de fin ») à partir de son texte, sans lire le code JavaScript :
- fin demandée = date du reporting ;
- début demandé = fin décalée de 1, 3, 6 ou 12 mois, règle de fin de mois (une fin de mois donne la fin du mois
  cible ; sinon même jour, borné au dernier jour du mois cible) ; YTD = 31/12/N−1 ;
- chaque borne = dernière observation de date ≤ date demandée (aucun look-ahead) ; la valeur de cette observation
  doit exister (pas de repli silencieux sur une observation plus ancienne) ; écart ≤ seuil explicite ;
- début > 0, fin ≥ 0, deux observations distinctes ; performance = fin / début − 1 (Decimal).
Données exclusivement synthétiques et déterministes."""
import calendar
import datetime as dt
from decimal import Decimal

import pytest

SCRIPTS = ['formula-preview', 'formula-functions', 'formula-preview-graph', 'calculation-contract', 'calculation-model',
           'table-data', 'period-return-preview', 'date-selection','period-performance', 'formula-source']
SOURCE = {'kind': 'nav_level', 'currency': 'EUR', 'distributions': 'unknown', 'sameSeries': True}
MONTHS = {'1M': 1, '3M': 3, '6M': 6, '1A': 12}


@pytest.fixture(scope='module')
def moteur(contrat):
    for name in SCRIPTS:
        contrat.add_script_tag(url='/static/js/atelier/' + name + '.js')
    return contrat


# ---------------------------------------------------------------- oracle indépendant
def d(s):
    return dt.date.fromisoformat(s)


def shift(end, n):
    y, m = divmod(end.month - 1 - n, 12)
    y, m = end.year + y, m + 1
    last = calendar.monthrange(y, m)[1]
    month_end = end.day == calendar.monthrange(end.year, end.month)[1]
    return dt.date(y, m, last if month_end else min(end.day, last))


def requested_start(period, end):
    return dt.date(end.year - 1, 12, 31) if period == 'YTD' else shift(end, MONTHS[period])


def oracle(points, period, reporting, max_age):
    end_req = d(reporting)
    start_req = requested_start(period, end_req)

    def observe(req):
        before = [p for p in points if d(p['date']) <= req]
        if not before:
            return None, 'aucune observation'
        p = max(before, key=lambda p: p['date'])
        if p['value'] is None:
            return None, 'valeur absente'
        if (req - d(p['date'])).days > max_age:
            return None, 'trop ancienne'
        return {'requested': req.isoformat(), 'observed': p['date'], 'value': p['value']}, None

    s, es = observe(start_req)
    e, ee = observe(end_req)
    if es or ee:
        return {'error': es or ee}
    if s['value'] <= 0 or e['value'] < 0 or s['observed'] >= e['observed']:
        return {'error': 'domaine'}
    return {'start': s, 'end': e, 'fraction': Decimal(str(e['value'])) / Decimal(str(s['value'])) - 1}


# ---------------------------------------------------------------- historiques synthétiques
def ouvres(debut, fin, f):
    """Jours ouvrés (lundi-vendredi) de debut à fin, valeur = f(indice)."""
    out, x, i = [], d(debut), 0
    while x <= d(fin):
        if x.weekday() < 5:
            out.append({'date': x.isoformat(), 'value': f(i)})
            i += 1
        x += dt.timedelta(days=1)
    return out


def fins_de_mois(annees, f):
    out, i = [], 0
    for y in annees:
        for m in range(1, 13):
            out.append({'date': dt.date(y, m, calendar.monthrange(y, m)[1]).isoformat(), 'value': f(i)})
            i += 1
    return out


HAUSSE = ouvres('2024-11-01', '2028-06-30', lambda i: 100 + i * 0.25)
BAISSE = ouvres('2024-11-01', '2028-06-30', lambda i: 400 - i * 0.25)
CONSTANTE = ouvres('2024-11-01', '2028-06-30', lambda i: 100.0)
MENSUELLE = fins_de_mois([2025, 2026, 2027], lambda i: 50 * (1.01 ** i))


def moteur_calc(page, points, period, reporting, max_age):
    return page.evaluate('''([pts,period,rep,max,src])=>{
      const r=DeckMaker.periodPerformance.calculate(null,period,rep,pts,{source:src,maxAgeDays:max});
      return r.error?{error:r.error}:{fraction:r.fraction,start:r.performance.start,end:r.performance.end};}''',
                         [points, period, reporting, max_age, SOURCE])


def compare(page, points, period, reporting, max_age):
    attendu, obtenu = oracle(points, period, reporting, max_age), moteur_calc(page, points, period, reporting, max_age)
    if 'error' in attendu:
        assert 'error' in obtenu, (attendu, obtenu)
        return attendu, obtenu
    assert 'error' not in obtenu, (attendu, obtenu)
    assert obtenu['start'] == attendu['start'] and obtenu['end'] == attendu['end'], (attendu, obtenu)
    assert abs(Decimal(str(obtenu['fraction'])) - attendu['fraction']) <= Decimal('1e-14'), (attendu, obtenu)
    return attendu, obtenu


# ---------------------------------------------------------------- tests
REPORTINGS = [
    '2026-08-31',   # lundi, fin de mois
    '2026-05-31',   # dimanche : fin observée le vendredi 29/05
    '2026-03-30',   # milieu de mois : 1M -> 28/02 (borné), 3M -> 30/12/2025
    '2028-03-31',   # année bissextile : 1M -> 29/02/2028 (mardi)
    '2027-03-31',   # non bissextile : 1M -> 28/02/2027 (dimanche, observé le 26/02)
    '2026-01-02',   # YTD : début 31/12/2025 (mercredi)
    '2027-01-04',   # YTD : début 31/12/2026 (jeudi) ; fin un lundi
]


@pytest.mark.parametrize('serie', ['HAUSSE', 'BAISSE', 'CONSTANTE'])
@pytest.mark.parametrize('period', ['1M', '3M', '6M', 'YTD', '1A'])
@pytest.mark.parametrize('reporting', REPORTINGS)
def test_quotidien_cinq_periodes_contre_oracle(moteur, serie, period, reporting):
    pts = globals()[serie]
    attendu, _ = compare(moteur, pts, period, reporting, 7)
    assert 'error' not in attendu
    if serie == 'CONSTANTE':
        assert attendu['fraction'] == 0
    assert (attendu['fraction'] > 0) == (serie == 'HAUSSE')


def test_cas_calendaires_verifies_a_la_main(moteur):
    # valeurs attendues écrites à la main, sans l'oracle
    r = moteur_calc(moteur, HAUSSE, '1M', '2026-05-31', 7)
    assert r['end'] == {'requested': '2026-05-31', 'observed': '2026-05-29', 'value': r['end']['value']}
    assert r['start']['requested'] == '2026-04-30' and r['start']['observed'] == '2026-04-30'
    r = moteur_calc(moteur, HAUSSE, '1M', '2028-03-31', 7)
    assert r['start']['requested'] == '2028-02-29' and r['start']['observed'] == '2028-02-29'
    r = moteur_calc(moteur, HAUSSE, '1M', '2027-03-31', 7)
    assert r['start']['requested'] == '2027-02-28' and r['start']['observed'] == '2027-02-26'
    r = moteur_calc(moteur, HAUSSE, '1M', '2026-03-30', 7)
    assert r['start']['requested'] == '2026-02-28' and r['start']['observed'] == '2026-02-27'
    r = moteur_calc(moteur, HAUSSE, 'YTD', '2026-01-02', 7)
    assert r['start']['requested'] == '2025-12-31' and r['start']['observed'] == '2025-12-31'
    r = moteur_calc(moteur, HAUSSE, '1A', '2026-08-31', 7)
    assert r['start']['requested'] == '2025-08-31' and r['start']['observed'] == '2025-08-29'


@pytest.mark.parametrize('period', ['1M', '3M', '6M', 'YTD', '1A'])
@pytest.mark.parametrize('reporting', ['2026-08-31', '2026-12-31', '2027-02-28'])
def test_mensuel_cinq_periodes_contre_oracle(moteur, period, reporting):
    attendu, _ = compare(moteur, MENSUELLE, period, reporting, 7)
    assert 'error' not in attendu
    if period == '1M':                                     # 50·1,01^(k+1) / 50·1,01^k − 1 = 1 %
        assert abs(attendu['fraction'] - Decimal('0.01')) < Decimal('1e-12')


def test_aucun_look_ahead(moteur):
    # des points postérieurs au reporting existent : jamais utilisés, même s'ils sont plus proches
    r = moteur_calc(moteur, HAUSSE, '1M', '2026-08-30', 7)          # dimanche
    assert r['end']['observed'] == '2026-08-28' and r['end']['requested'] == '2026-08-30'
    pts = [p for p in HAUSSE if p['date'] != '2026-07-31']             # début demandé non coté : jamais le 03/08
    r = moteur_calc(moteur, pts, '1M', '2026-08-31', 7)
    assert r['start']['observed'] == '2026-07-30'
    compare(moteur, pts, '1M', '2026-08-31', 7)


@pytest.mark.parametrize('cas', ['historique_insuffisant', 'trop_ancienne', 'valeur_absente_debut', 'valeur_absente_fin',
                                 'debut_nul', 'debut_negatif', 'serie_vide', 'reporting_avant_historique'])
def test_erreurs_explicites(moteur, cas):
    pts, period, reporting, max_age = [dict(p) for p in HAUSSE], '1A', '2026-08-31', 7
    if cas == 'historique_insuffisant':
        pts = [p for p in pts if p['date'] >= '2026-01-01']
    if cas == 'trop_ancienne':
        pts = [p for p in pts if not ('2025-08-10' <= p['date'] <= '2025-08-31')]   # écart de 21 jours > 7
    if cas == 'valeur_absente_debut':
        next(p for p in pts if p['date'] == '2025-08-29')['value'] = None
    if cas == 'valeur_absente_fin':
        next(p for p in pts if p['date'] == '2026-08-31')['value'] = None
    if cas == 'debut_nul':
        next(p for p in pts if p['date'] == '2025-08-29')['value'] = 0
    if cas == 'debut_negatif':
        next(p for p in pts if p['date'] == '2025-08-29')['value'] = -5
    if cas == 'serie_vide':
        pts = []
    if cas == 'reporting_avant_historique':
        reporting = '2024-10-31'
    assert 'error' in oracle(pts, period, reporting, max_age)
    assert 'error' in moteur_calc(moteur, pts, period, reporting, max_age)


def test_fin_nulle_donne_moins_cent_pour_cent(moteur):
    pts = [dict(p) for p in HAUSSE]
    next(p for p in pts if p['date'] == '2026-08-31')['value'] = 0
    attendu, obtenu = compare(moteur, pts, '1M', '2026-08-31', 7)
    assert attendu['fraction'] == -1 and obtenu['fraction'] == -1


def test_seuil_exact_accepte_et_depasse_refuse(moteur):
    pts = [p for p in MENSUELLE if p['date'] != '2026-07-31'] + [{'date': '2026-07-24', 'value': 60.0}]
    pts.sort(key=lambda p: p['date'])
    a, _ = compare(moteur, pts, '1M', '2026-08-31', 7)                    # 31/07 − 24/07 = 7 j : accepté
    assert a['start']['observed'] == '2026-07-24'
    assert 'error' in compare(moteur, pts, '1M', '2026-08-31', 6)[1]      # seuil 6 j : refusé


def test_formule_lit_le_snapshot_persiste_et_refuse_une_provenance_perimee(moteur):
    """Au niveau de la formule : la valeur vient des deux bornes persistées ; un reporting déplacé exige une
    actualisation explicite (aucune relecture réseau, aucun calcul sur des dates non vérifiées)."""
    r = moteur_calc(moteur, HAUSSE, '3M', '2026-08-31', 7)
    perf = {'version': 'level-return-1', 'period': '3M', 'maxAgeDays': 7, 'source': SOURCE, 'start': r['start'], 'end': r['end']}
    out = moteur.evaluate('''([perf,src])=>{
      window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1',formulaSources:'trame-source-1'};
      const b={bindingId:'b1',role:'series',seriesId:'fixture|SYNTH|NAV',universeId:'fixture',label:'S',dateRule:{kind:'report'},
        observation:{requested:perf.end.requested,observed:perf.end.observed},performance:perf};
      const cell={value:null,bindingId:null,formula:{expr:'=PERF_SOURCE("3M")*100',sourceBindingId:'b1',dialect:'trame-fr-1'}};
      const e={elementId:'t',kind:'table',bindings:[b],style:{showHeader:false},content:{columns:[{columnKey:'c1'}],rows:[{rowKey:'r1',cells:{c1:cell}}]}};
      const ok=DeckMaker.formulaSource.read(e,cell,'3M','2026-08-31');
      let moved=null;try{DeckMaker.formulaSource.read(e,cell,'3M','2026-09-30');}catch(x){moved=x.kind;}
      let period=null;try{DeckMaker.formulaSource.read(e,cell,'1M','2026-08-31');}catch(x){period=x.kind;}
      return {ok,moved,period};}''', [perf, SOURCE])
    assert out['ok'] == r['fraction'] and out['moved'] == 'SOURCE' and out['period'] == 'SOURCE'
