# Trame — data-bound PowerPoint presentations, rebuilt in the browser

Trame turns static PowerPoint decks into **living presentations**. You import a `.pptx`. Trame rebuilds every slide
as editable objects (native charts, including pies and doughnuts, tables, text, shapes and images) in a browser
workspace. Each chart series or table cell can then be **bound to a data series**. One click refreshes the whole deck
at a chosen as-of date. The result exports back to PowerPoint with native, editable charts, or to PDF.

This is a public edition of an internal tool built by a two-person team at an asset management firm. The workspace
grew out of a colleague's proof of concept ("Deck Maker"). Business pages tied to the firm's funds, the AI assistant
and its automation API have been removed. The market data service is **simulated in-process** (fictitious
universes), so everything runs on any machine.

![Workspace: an imported chart rebuilt as a native chart, with its series panel](docs/workspace.png)

## Quick start

```bash
make demo   # venv + server on http://localhost:7023 (TRAME_DEMO=true)
make test   # Python and JS-parity tests, no network
```

Python 3.12 (tested). On first start, the demo generates a sample deck with python-pptx (line chart, bar chart, table,
doughnut) and imports it through the real pipeline. Open it, select a chart, then use **Données** to bind its series
to the demo catalogue (fictitious equities, indices and macro series).

Optional: install LibreOffice and `pdftoppm` (poppler) to render the original slides during import. Objects the
workspace cannot draw natively are cut out of that render. Without them, imports still work.

![Home: import, recent presentations](docs/home.png)

## What is inside

| Area | Where | Notes |
|---|---|---|
| Import | `trame/lecture.py`, `trame/conversion.py` | python-pptx inventory and full reconstruction: chart XML, including embedded workbook values, number formats, axes and legends; tables with merged cells and borders; grouped and rotated shapes |
| Document model | `trame/poc2.py`, `static/js/atelier/contrats.js` | One versioned JSON schema for a presentation, validated **identically in Python and JavaScript**: parity tests run the JS validator under Node against the same fixtures |
| Workspace | `static/js/atelier/` (no build step) | Ribbon editor: slides, selection and snapping, undo/redo, comments, themes, conditional formatting, a formula bar with its own calculation engine, presentation mode with a presenter window |
| Charts and tables | `chart-render.js`, `table-render.js`, `trame/export_graphiques.py` | SVG rendering in the browser; the PowerPoint export recomputes the same layout (axis scale, label fitting, legend placement) and checks it against the JS engine |
| Data binding | `trame/donnees.py`, `trame/regles_dates.py`, `trame/pit.py` | Series `universe|ticker|field`; relative date rules (latest, month-end, YTD, offsets) on a Euronext calendar; one point-in-time anchor per refresh so every object of a deck uses the same date |
| Other sources | `trame/query_source.py`, `trame/excel_source.py` | Tables and charts imported from a [Query](https://github.com/VNAZZARENO/query-public) result and refreshed in place; read-only Excel workbooks under configured roots (off by default) |
| Export | `trame/export_pptx.py`, `trame/export_pdf.py` | Native PowerPoint charts with their data workbook; PDF printed by a headless browser from the same renderer (Playwright, `TRAME_EXPORT_PDF=1`) |
| Storage | `trame/projets.py`, `trame/fichiers.py` | Projects as JSON files with atomic writes, revisions and conflict detection (409 instead of silent overwrite), a recycle bin |

The market data service is reached through one function, `app.state.dataloader(path)`, and five read-only paths.
In demo mode, `trame/demo.py` answers them; otherwise they go over HTTP to a DataLoader such as
[data_loader-public](https://github.com/VNAZZARENO/data_loader-public) (`TRAME_DATALOADER_URL`).

## Tests

`make test` runs each test folder in its own process (some test modules share names across folders). Browser tests
drive the real workspace with Playwright and Microsoft Edge, the target browser. Where Edge is not installed, they
are skipped and the reason is printed (`tests/conftest.py`). Python, contract and JS-parity tests run everywhere.

## Notes

- UI, code comments and identifiers are mostly in French, the team's working language.
- No authentication, by design: the tool runs behind an intranet proxy (`X-Proxy-Prefix` is honoured).
- All data shown by the demo is fictitious.

---

## Français

**Trame** rend vivantes les présentations PowerPoint. On importe un `.pptx`. Trame reconstruit chaque slide en objets
modifiables (graphes natifs, camemberts et anneaux compris, tableaux, textes, formes, images) dans un atelier web.
Chaque série d'un graphe ou cellule d'un tableau se relie ensuite à une série de données. Un clic actualise toute la
présentation à une date d'arrêté. L'export se fait en PowerPoint (graphes natifs modifiables) ou en PDF.

Édition publique d'un outil interne construit à deux dans une société de gestion. L'atelier est issu de la preuve de
concept d'un collègue (« Deck Maker »). Les pages liées aux fonds de la société, l'assistant IA et son API de pilotage
sont retirés. Le service de données de marché est **simulé en mémoire** (univers fictifs).

```bash
make demo   # http://localhost:7023, deck d'exemple importé au premier démarrage
make test   # tests Python, contrat et parité JS, sans réseau
```

Points d'architecture :

- **Un seul schéma de présentation**, validé à l'identique en Python et en JavaScript.
- **Rendu SVG** dans le navigateur, refait à l'identique par l'export PowerPoint.
- **Règles de dates relatives** sur calendrier Euronext, avec une ancre unique par actualisation.
- **Enregistrement** atomique, révisions et conflits explicites.

Les tests de navigateur visent Edge ; sans lui, ils sont ignorés avec leur raison. Toutes les données de la démo sont
fictives.
