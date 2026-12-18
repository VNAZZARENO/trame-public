'use strict';

const assert = require('node:assert/strict');
const path = require('node:path');
const { test } = require('node:test');

global.window = global;
const atelier = path.resolve(__dirname, '../../static/js/atelier');
for (const name of ['contrats', 'axis-x', 'chart-render', 'element-ops']) {
  require(path.join(atelier, name + '.js'));
}
const { utils: U, workspace } = DeckMaker;
const { charts, ops07 } = workspace;
const days = ['2026-01-02', '2026-01-05', '2026-01-06', '2026-01-12'];
const observations = values => values.map((y, i) => ({ x: days[i], y }));
const zone = extra => ({ id: 'zone-1', mode: 'under', seriesA: 's1', color: '#A000FF', opacity: 35, enabled: true, ...extra });
const pair = () => zone({ mode: 'between', seriesB: 's2' });

function fixture() {
  const project = U.createBlankProject({ name: 'P12-13' });
  const element = U.createElement('chart', { name: 'Courbes' });
  const addition = ops07.addSeries(element);
  assert.ok(addition.ok);
  const chart = addition.replace;
  chart.content.xKind = 'date';
  chart.content.series[0].cachedPoints = observations([-4, 4, 10, -5]);
  chart.content.series[1].cachedPoints = observations([4, -4, 0, 3]);
  chart.style.axisX.timeScale = 'time';
  project.slides[0].elements.push(chart);
  return { project, chart };
}

function geometry(chart, ...zones) {
  const { content, style } = charts.rebased(chart.content, chart.style);
  return charts.fillGeometry(content, style, charts.xyModel(content, content.series, style), zones);
}

test('des valeurs négatives et un croisement exact produisent deux triangles', () => {
  const { chart } = fixture();
  const [entry] = geometry(chart, pair());
  assert.equal(entry.segments.length, 3);
  assert.equal(charts.fillPath(entry.segments.slice(0, 1), i => i * 10, y => y, 99),
    'M0.00 -4.00L5.00 0.00L0.00 4.00Z M5.00 0.00L10.00 4.00L10.00 -4.00Z');
  const [under] = geometry(chart, zone());
  assert.match(charts.fillPath(under.segments, i => i * 10, y => y, 99), /L0.00 99.00Z/);
});

test('les intervalles exigent les mêmes dates, sans ignorer zéro ni relier les lacunes', () => {
  const { chart } = fixture();
  chart.content.series[1].cachedPoints = [
    { x: days[0], y: 3 }, { x: days[2], y: 0 }, { x: days[3], y: 3 }
  ];
  assert.deepEqual(geometry(chart, pair())[0].segments.map(s => [s.start, s.end, s.lower.from]), [[2, 3, 0]]);
  chart.content.series[0].cachedPoints[2].y = null;
  assert.equal(geometry(chart, pair())[0].segments.length, 0);
  assert.deepEqual(geometry(chart, zone())[0].segments.map(s => [s.start, s.end]), [[0, 1]]);
});

test('une date répétée est ambiguë localement et le tri chronologique est sans mutation', () => {
  const { chart } = fixture();
  chart.content.series[0].cachedPoints.reverse();
  const before = JSON.stringify(chart.content);
  assert.equal(geometry(chart, pair())[0].segments.length, 3);
  assert.equal(JSON.stringify(chart.content), before);
  chart.content.series[0].cachedPoints.push({ x: days[1], y: 25 });
  assert.deepEqual(geometry(chart, pair())[0].segments.map(s => [s.start, s.end]), [[2, 3]]);
});

test('une courbe secondaire peut être remplie seule et les paires respectent le même axe', () => {
  const { chart } = fixture();
  chart.style.axisY2 = { min: -50, max: 50 };
  chart.style.seriesStyles.s2.axis = 'secondary';
  assert.equal(geometry(chart, zone({ seriesA: 's2' }))[0].segments.length, 3);
  assert.match(geometry(chart, pair())[0].reason, /même axe/);
  chart.style.seriesStyles.s1.axis = 'secondary';
  assert.equal(geometry(chart, pair())[0].segments.length, 3);
  chart.content.chartType = 'column';
  chart.style.seriesStyles.s2.chartType = 'line';
  assert.deepEqual(charts.fillSeries(chart.content, chart.style).map(s => s.key), ['s2']);
  chart.content.chartType = 'scatter';
  assert.deepEqual(charts.fillSeries(chart.content, chart.style), []);
});

test('une série disparue reste signalée et sa clé ne peut pas être réattribuée', () => {
  const { chart } = fixture();
  chart.style.fillZones = [pair()];
  const removal = ops07.removeSeries(chart, 's2');
  assert.ok(removal.ok);
  assert.match(geometry(removal.replace, pair())[0].reason, /absente/);
  assert.equal(ops07.addSeries(removal.replace, { seriesKey: 's2' }).ok, false);
  assert.equal(ops07.addSeries(removal.replace).replace.content.series.at(-1).seriesKey, 's3');
});

test('des pourcentages de natures déclarées différentes et un axe Y invalide suspendent la bande', () => {
  const { chart } = fixture();
  chart.content.series[0].percentNature = 'cumulative';
  chart.content.series[1].percentNature = 'other';
  assert.match(geometry(chart, pair())[0].reason, /natures/);
  assert.equal(geometry(chart, zone())[0].segments.length, 3);
  chart.style.axisY.min = 50;
  chart.style.axisY.max = -50;
  assert.match(geometry(chart, zone())[0].reason, /limites/);
});

test('l’axe temporel et le recalage Base 100 restent les seuls modèles utilisés', () => {
  const { chart } = fixture();
  const original = JSON.stringify(chart.content);
  chart.style.rebase = true;
  chart.style.axisX.min = days[1];
  chart.style.axisX.max = days[3];
  const { content, style } = charts.rebased(chart.content, chart.style);
  const model = charts.xyModel(content, content.series, style);
  assert.equal(model.timeMode, true);
  assert.deepEqual(model.cats, days.slice(1));
  assert.equal(geometry(chart, pair())[0].segments[0].upper.from, 100);
  assert.equal(JSON.stringify(chart.content), original);
});

test('formes persistées, duplication et cas invalides passent le vrai validateur', () => {
  const { project, chart } = fixture();
  assert.ok(U.validateProject(project).ok);
  const invalid = [
    null, [zone({ opacity: 0.5 })], [zone({ enabled: 1 })], [zone({ color: '#123' })],
    [zone(), zone()], [zone({ mode: 'between', seriesB: 's1' })], [zone({ seriesB: 's2' })]
  ];
  for (const zones of invalid) {
    chart.style.fillZones = zones;
    assert.equal(U.validateProject(project).ok, false, JSON.stringify(zones));
  }
  chart.style.fillZones = [zone({ seriesA: 'retiree', opacity: 0 }), { ...pair(), id: U.createId('chartFillZone'), opacity: 100 }];
  const copy = U.duplicateElement(chart).element;
  assert.deepEqual(copy.style.fillZones, chart.style.fillZones);
  assert.deepEqual(copy.content.series, chart.content.series.map((s, i) => ({ ...s, bindingId: copy.content.series[i].bindingId })));
  copy.style.fillZones[0].color = '#000000';
  assert.equal(chart.style.fillZones[0].color, '#A000FF');
  assert.ok(U.validateProject(JSON.parse(JSON.stringify(project))).ok);
});

test('le rendu SVG commun dessine les zones sous les traits et applique des opacités indépendantes', () => {
  class SvgNode {
    constructor(name) {
      this.name = name;
      this.children = [];
      this.attrs = {};
      this.style = {};
    }
    get firstChild() { return this.children[0] || null; }
    get lastChild() { return this.children.at(-1) || null; }
    get childNodes() { return this.children; }
    get nextSibling() { return this.parentNode?.children[this.parentNode.children.indexOf(this) + 1] || null; }
    setAttribute(key, value) { this.attrs[key] = String(value); }
    getAttribute(key) { return this.attrs[key] ?? null; }
    appendChild(n) { return this.insertBefore(n, null); }
    insertBefore(n, sibling) {
      n.parentNode = this;
      this.children.splice(sibling ? this.children.indexOf(sibling) : this.children.length, 0, n);
      return n;
    }
    matches(selector) {
      return selector.startsWith('[') ? this.getAttribute(selector.slice(1, -1)) !== null : this.name === selector;
    }
    closest(selector) { return this.matches(selector) ? this : this.parentNode?.closest(selector); }
    querySelectorAll(selector) {
      return this.children.flatMap(n => [...(n.matches(selector) ? [n] : []), ...n.querySelectorAll(selector)]);
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  }
  global.document = {
    createElement: name => new SvgNode(name),
    createElementNS: (namespace, name) => new SvgNode(name)
  };
  const { chart } = fixture();
  chart.style.seriesStyles.s1.lineOpacity = 0.21;
  chart.style.fillZones = [zone(), { ...pair(), id: 'zone-2', opacity: 60 }, zone({ id: 'zone-3', enabled: false })];
  const before = JSON.stringify(chart);
  const body = new SvgNode('div');
  charts.render(body, chart, false);
  const fills = body.querySelectorAll('[data-dm-fill-zone]');
  assert.deepEqual(fills.map(n => n.getAttribute('fill-opacity')), ['0.35', '0.6']);
  const data = body.querySelector('[data-dm-clip]');
  const line = data.children.find(n => n.name === 'path' && n.getAttribute('data-chart-key') === 's1');
  assert.equal(line.getAttribute('stroke-opacity'), '0.21');
  assert.ok(data.children.indexOf(fills[0].parentNode) < data.children.indexOf(line));
  assert.equal(fills[0].parentNode.getAttribute('pointer-events'), 'none');
  const clip = data.querySelector('clipPath');
  const clipRect = clip.children[0];
  const bottom = +clipRect.getAttribute('y') + +clipRect.getAttribute('height');
  assert.ok(fills[0].getAttribute('d').includes(' ' + bottom.toFixed(2) + 'Z'));
  assert.equal(JSON.stringify(chart), before);

  delete chart.style.fillZones;
  const previous = new SvgNode('div');
  charts.render(previous, chart, false);
  assert.equal(previous.querySelectorAll('[data-dm-fill-zone]').length, 0);
  assert.equal(previous.querySelector('[data-dm-clip]').children.find(n => n.getAttribute('data-chart-key') === 's1').getAttribute('d'),
    line.getAttribute('d'));
});
