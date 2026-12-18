"""D14 — débordement d'une légende AUTOMATIQUE lié à sa position réelle (titre qui la décale, graphique très bas).

Moteur SVG réel dans Chromium ; ORACLE INDÉPENDANT = boîtes (getBBox) des textes de légende effectivement rendus, comparées
aux quatre bords du graphique. Les cas dont la mesure est ambiguë (à moins de 2 pt du bord) ne servent pas d'oracle ;
l'attribut d'alerte data-legend-overflow doit suivre la mesure partout ailleurs. Aucun changement de disposition."""
import pytest

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401

RENDU = """([cfg]) => {
  const U = DeckMaker.utils, e = U.createElement('chart', { name: 'G' });
  e.layout = { x: 0, y: 0, width: cfg.W / 960, height: cfg.H / 540, rotation: 0 };
  e.bindings = [];
  const n = cfg.n, noms = cfg.noms || Array.from({ length: n }, (_, i) => 'Part ' + (i + 1));
  e.content = { chartType: 'doughnut', xKind: 'category', series: [], slices: noms.map((l, i) => ({ sliceKey: 'p' + (i + 1), label: l, value: 10 + i, bindingId: null })) };
  delete e.style.seriesStyles;
  e.style.sliceStyles = Object.fromEntries(noms.map((l, i) => ['p' + (i + 1), { color: '#2A78D6' }]));
  e.style.pie = { holeRatio: 0.5 }; e.style.fontSizePt = cfg.fs; e.style.showLegend = true; e.style.legendPosition = cfg.pos;
  e.style.showTitle = !!cfg.titre; e.style.title = cfg.titre || null;
  const avant = JSON.stringify(e), div = document.createElement('div'); document.body.appendChild(div);
  DeckMaker.workspace.charts.render(div, e);
  const svg = div.querySelector('svg'), vb = svg.viewBox.baseVal, g = svg.querySelector('.dm-workspace-chart__legend');
  const boites = [...g.querySelectorAll('text[data-legend-key]')].map(t => { const b = t.getBBox(); return [b.x, b.y, b.x + b.width, b.y + b.height]; });
  const r = { W: vb.width, H: vb.height, n: noms.length, boites, marque: g.hasAttribute('data-legend-overflow'), modeleInchange: JSON.stringify(e) === avant };
  div.remove();
  return r; }"""


def depassement(r):
    """Dépassement maximal (pt) des textes réellement rendus au-delà des quatre bords (≤ 0 : tout est dedans ; aucun texte rendu : -inf)."""
    return max((max(-x0, -y0, x1 - r['W'], y1 - r['H']) for x0, y0, x1, y1 in r['boites']), default=float('-inf'))


# nom, configuration, doit déborder réellement (sanity de l'oracle), None = laisser la mesure décider
CAS = [
    ('gauche sans titre, contenue', dict(W=240, H=200, n=7, fs=18, pos='left'), False),
    ('gauche avec titre (cas du contre-audit)', dict(W=240, H=200, n=7, fs=18, pos='left', titre='Titre'), True),
    ('droite avec titre', dict(W=240, H=200, n=7, fs=18, pos='right', titre='Titre'), True),
    ('haut avec titre', dict(W=240, H=200, n=12, fs=18, pos='top', titre='Titre', noms=[f'Fonds numéro {i}' for i in range(12)]), True),
    ('bas, débordement par le haut', dict(W=240, H=60, n=12, fs=18, pos='bottom'), True),
    ('haut avec titre, besoin < hauteur mais décalée', dict(W=240, H=120, n=8, fs=18, pos='top', titre='Titre'), True),
    ('bas très bas, besoin < hauteur mais déborde par le haut', dict(W=240, H=74, n=6, fs=18, pos='bottom'), True),
    ('gauche valide petite police avec titre', dict(W=320, H=300, n=4, fs=11, pos='left', titre='Titre'), False),
    ('droite valide', dict(W=320, H=300, n=4, fs=11, pos='right'), False),
    ('haut valide avec titre', dict(W=320, H=300, n=4, fs=11, pos='top', titre='Titre'), False),
    ('bas valide', dict(W=320, H=300, n=4, fs=11, pos='bottom', titre='Titre'), False),
]


@pytest.mark.parametrize('nom, cfg, doit_deborder', CAS, ids=[c[0] for c in CAS])
def test_d14_alerte_suit_la_position_reellement_rendue(app, nom, cfg, doit_deborder):  # noqa: F811
    page, _ = app()
    r = page.evaluate(RENDU, [cfg])
    d = depassement(r)
    assert r['modeleInchange']                                       # le rendu ne modifie jamais le modèle
    # P10-07 D1 : une légende AUTOMATIQUE trop grande n'est plus dessinée hors du graphique (données prioritaires) : les entrées qui ne tiennent
    # pas ne sont pas dessinées. Oracle étendu : « à signaler » = texte rendu hors du graphique OU entrées non rendues (len(boites) < n).
    incomplet = len(r['boites']) < r['n']
    assert d <= 2, (nom, 'D1 : aucun texte de légende automatique hors du graphique', round(d, 2))
    if doit_deborder is not None:
        assert ((d > 2) or incomplet) == doit_deborder, (nom, 'oracle', d, len(r['boites']), r['n'])   # l'oracle confirme la nature du cas
    if abs(d) > 2 or incomplet:                                      # hors zone ambiguë : l'alerte suit exactement le rendu
        assert r['marque'] == ((d > 0) or incomplet), (nom, 'dépassement mesuré', round(d, 2), 'rendues', len(r['boites']), 'alerte', r['marque'])


def test_d14_debordement_horizontal_et_arrondi(app):  # noqa: F811
    page, _ = app()
    # horizontal : un nom bien plus large que le graphique (légende haute) → impossible, signalé (besoin > largeur)
    r = page.evaluate(RENDU, [dict(W=120, H=200, n=2, fs=14, pos='top', noms=['x' * 90, 'y' * 90])])
    assert r['marque'] is True
    # arrondi : fonction pure du moteur réel, bloc dont le bas du texte est à H ± 0,4 pt (toléré) puis H + 0,6 pt (signalé)
    f = "([a, b, h]) => DeckMaker.workspace.charts.legendPlacementOverflow([0, 0, 50, b], h, 16.2, 240, a)"
    for horiz, coef in ((False, 0.7), (True, 0.2)):
        bas = 200 + coef * 16.2        # hauteur de bloc telle que le bas du texte tombe pile sur H = 200
        assert page.evaluate(f, [200, bas + 0.4, horiz]) is False
        assert page.evaluate(f, [200, bas + 0.6, horiz]) is True
        assert page.evaluate(f, [200, bas - 5, horiz]) is False
