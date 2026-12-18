"""TASK 04 : huit scénarios ciblés, données synthétiques, aucun accès au data/ réel."""
import copy

import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur sur port libre, data_dir temporaire
from test_personnalisation import annuler, enregistrer
from test_task07_avance import CREER, LIEE, elements_de_test, el_serveur, td


@pytest.fixture
def ops(navigateur, adresse):
    context = navigateur.new_context()
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_workspace.html")
    page.evaluate("""() => {
      window.O = DeckMaker.workspace.ops07;
      window.fresh = () => {
        const e = DeckMaker.workspace.tableStructure.create(3, 3).element;
        e.bindings = [];
        e.content.rows.forEach(r => Object.values(r.cells).forEach(c => c.bindingId = null));
        e.style.cellStyles = {r1: {c1: {bold: true}, c2: {italic: true}}, r2: {c2: {color: '#123456'}}};
        return e;
      };
      window.rect = (r0=0, c0=0, r1=0, c1=1) => {
        const out=[];
        for(let r=r0;r<=r1;r++) for(let c=c0;c<=c1;c++) out.push({row:'r'+(r+1),col:'c'+(c+1)});
        return out;
      };
      window.run = (e, cells=rect(), op='mergeCells') => {
        const before=JSON.stringify(e), result=O[op](e,cells);
        if(JSON.stringify(e)!==before) throw Error('Mutation de l’entrée');
        if(result.ok) {
          const p=DeckMaker.utils.createBlankProject();
          p.slides[0].elements=[result.replace];
          const v=DeckMaker.utils.validateProject(p);
          if(!v.ok) throw Error(JSON.stringify(v.errors));
          if(!O.linkedDataPreserved(e,result.replace).ok) throw Error('Liaison financière altérée');
        }
        return {before:JSON.parse(before),result};
      };
    }""")
    yield page
    context.close()
    assert not errors, errors


def test_01_vide_vide_sans_creation_ni_effacement(ops):
    r = ops.evaluate("() => run(fresh(),rect(0,0,1,1).reverse())")
    before, after = r["before"], r["result"]["replace"]
    assert after["bindings"] == []
    assert after["content"]["merges"] == [{"rowKey": "r1", "columnKey": "c1", "rowSpan": 2, "colSpan": 2}]
    del after["content"]["merges"]
    assert after == before, "valeurs, styles, identifiants et cellules inchangés"
    r = ops.evaluate("() => run(fresh(),[{row:'r1',col:'c1'},{row:'r2',col:'c2'}])")
    assert not r["result"]["ok"] and "rectangulaire" in r["result"]["message"]


def test_02_valeur_unique_origine_exacte_et_type(ops):
    for value in [1234.56789, "001,20 €", 0]:
        r = ops.evaluate("v => {const e=fresh();e.content.rows[0].cells.c1.value=v;return run(e);}", value)
        after = r["result"]["replace"]
        assert after["content"]["rows"] == r["before"]["content"]["rows"]
        assert after["style"] == r["before"]["style"]
        assert type(after["content"]["rows"][0]["cells"]["c1"]["value"]) is type(value)


def test_03_valeur_hors_origine_style_et_format_source(ops):
    for source in [{"row": "r1", "col": "c2"}, {"row": "r2", "col": "c2"}]:
        for value in [0, 12.3456789, "001,20 €"]:
            r = ops.evaluate("""a => {
              const e=fresh(),s=a.source,ri=Number(s.row.slice(1))-1;
              e.content.rows[ri].cells[s.col].value=a.value;
              e.style.rowStyles={r1:{color:'#111111'},r2:{bold:true,background:'#EEDDCC',color:'#123456'}};
              e.style.cellStyles[s.row]=e.style.cellStyles[s.row]||{};
              e.style.cellStyles[s.row][s.col]={italic:true,fontSizePt:17,verticalAlign:'top',
                borders:{bottom:{widthPt:2,dash:'dotted',color:'#ABCDEF'}}};
              e.style.columnStyles.c2.align='right';
              e.style.columnStyles.c1.format=e.style.columnStyles.c2.format={kind:'currency',decimals:3,currency:'EUR'};
              return run(e,rect(0,0,ri,1).reverse());
            }""", {"source": source, "value": value})
            after, before = r["result"]["replace"], r["before"]
            src = int(source["row"][1:]) - 1
            assert after["content"]["rows"][0]["cells"]["c1"] == before["content"]["rows"][src]["cells"]["c2"]
            assert after["content"]["rows"][src]["cells"]["c2"] == before["content"]["rows"][0]["cells"]["c1"]
            assert after["style"]["columnStyles"] == before["style"]["columnStyles"]
            own = after["style"]["cellStyles"]["r1"]["c1"]
            assert own["italic"] and own["fontSizePt"] == 17 and own["verticalAlign"] == "top" and own["align"] == "right"
            assert own["borders"] == before["style"]["cellStyles"][source["row"]]["c2"]["borders"]
            assert after["style"]["cellStyles"][source["row"]]["c2"] == before["style"]["cellStyles"][source["row"]]["c2"]
            if src:
                assert own["bold"] and own["color"] == "#123456" and own["background"] == "#EEDDCC"
    # Format de colonne incompatible / fond non représentable : refus atomique.
    r = ops.evaluate("""() => {
      const e=fresh();e.content.rows[1].cells.c2.value=42;
      e.style.columnStyles.c2.format={kind:'percent',decimals:2,currency:null};const format=run(e,rect(0,0,1,1));
      e.style.columnStyles.c2.format=e.style.columnStyles.c1.format;
      e.style.rowStyles={r1:{background:'#123456'}};const background=run(e,rect(0,0,1,1));
      delete e.style.rowStyles;e.style.zebra=true;const zebra=run(e,rect(0,0,1,1));
      return {format,background,zebra};
    }""")
    assert not r["format"]["result"]["ok"]
    assert "format" in r["format"]["result"]["message"]
    # A white opaque base makes the former inherited background representable.
    for name in ["background", "zebra"]:
        assert r[name]["result"]["ok"]
        after = r[name]["result"]["replace"]
        assert after["content"]["rows"][0]["cells"]["c1"]["value"] == 42
        if name == "background":
            assert after["style"]["cellStyles"]["r1"]["c1"]["background"] == "#FFFFFF"
        else:
            assert after["style"]["bodyBackground"] == "#FFFFFF"


def test_04_plusieurs_valeurs_meme_identiques_refusees(ops):
    for values in [[12, 34], [12, 12], ["A", "A"]]:
        r = ops.evaluate("v => {const e=fresh();e.content.rows[0].cells.c1.value=v[0];e.content.rows[0].cells.c2.value=v[1];return run(e);}", values)
        assert not r["result"]["ok"] and "plusieurs cellules" in r["result"]["message"]


def test_05_zero_espaces_null_texte_sans_normalisation(ops):
    r = ops.evaluate("""() => {
      const e=fresh();e.content.rows[0].cells.c1.value=0;e.content.rows[0].cells.c2.value=null;
      const empty=run(e);
      e.content.rows[0].cells.c2.value='   '; const spaces=run(e);
      e.content.rows[0].cells.c2.value='texte'; const text=run(e);
      e.content.rows[0].cells.c1.value='   ';e.content.rows[0].cells.c2.value='';const kept=run(e);
      return {empty,spaces,text,kept};
    }""")
    assert r["empty"]["result"]["replace"]["content"]["rows"][0]["cells"] == r["empty"]["before"]["content"]["rows"][0]["cells"]
    assert not r["spaces"]["result"]["ok"] and not r["text"]["result"]["ok"]
    assert r["kept"]["result"]["replace"]["content"]["rows"][0]["cells"]["c1"]["value"] == "   "


def test_06_fusions_existantes_entetes_et_defusion_ciblee(ops):
    r = ops.evaluate("""() => {
      const e=fresh();e.content.merges=[
        {rowKey:'r1',columnKey:'c1',rowSpan:1,colSpan:2},
        {rowKey:'r3',columnKey:'c2',rowSpan:1,colSpan:2}];
      const crossing=run(e,rect(0,0,1,1)),origin=run(e,[{row:'r1',col:'c1'}]);
      const unmerge=run(e,[{row:'r1',col:'c1'}],'unmergeCells');
      const header=run(fresh(),[{row:null,col:'c1'},{row:null,col:'c2'}]);
      const hidden=fresh();hidden.style.showHeader=false;
      return {crossing,origin,unmerge,header,hidden:run(hidden,[{row:null,col:'c1'}])};
    }""")
    for name in ["crossing", "origin"]:
        assert not r[name]["result"]["ok"] and "fusion existante" in r[name]["result"]["message"]
    for name in ["header", "hidden"]:
        assert not r[name]["result"]["ok"] and "en-tête" in r[name]["result"]["message"]
    after = r["unmerge"]["result"]["replace"]
    assert after["content"].pop("merges") == [{"rowKey": "r3", "columnKey": "c2", "rowSpan": 1, "colSpan": 2}]
    before = r["unmerge"]["before"]
    del before["content"]["merges"]
    assert after == before


def test_07_bindings_origine_conserves_et_recouverts_refuses(ops):
    r = ops.evaluate("""() => {
      const results=[];
      for(const seriesId of [null,'fixture_taux|ZZTX10 XX|YIELD']) {
        for(const col of ['c1','c2']) {
          const e=fresh();e.bindings=[{bindingId:'b-stable',role:'cell',label:'Liaison stable',seriesId,
            universeId:seriesId?'fixture_taux':null}];
          e.content.rows[0].cells[col]={value:0,bindingId:'b-stable'};
          results.push({col,...run(e)});
          e.content.rows[0].cells[col].value=null;
          results.push({col,...run(e)});
        }
      }
      return results;
    }""")
    for item in r:
        if item["col"] == "c1" or item["before"]["content"]["rows"][0]["cells"]["c2"]["value"] == 0:
            after = item["result"]["replace"]
            assert after["bindings"] == item["before"]["bindings"]
            if item["col"] == "c1":
                assert after["content"]["rows"] == item["before"]["content"]["rows"]
            else:
                assert after["content"]["rows"][0]["cells"]["c1"] == {"value": 0, "bindingId": "b-stable"}
                assert after["content"]["rows"][0]["cells"]["c2"] == {"value": "", "bindingId": None}
        elif item["before"]["bindings"][0]["seriesId"] is None:
            # Option B (décision du 27/10/2026, intégration phase 3) : la liaison LIBRE d'une cellule vide
            # couverte est retirée proprement ; une liaison reliée reste un refus (branche suivante).
            after = item["result"]["replace"]
            assert item["result"]["ok"] and after["bindings"] == []
            assert after["content"]["rows"][0]["cells"]["c2"] == {"value": None, "bindingId": None}
        else:
            assert not item["result"]["ok"] and "liaison, reliée ou non" in item["result"]["message"]
    r = ops.evaluate("""() => {
      const e=DeckMaker.workspace.tableStructure.create(2,2).element;
      e.content.rows[0].cells.c2.value=42;return run(e);
    }""")
    # Option B : la liaison libre de l'origine vide est retirée ; la valeur 42 et sa liaison passent à l'origine
    after, src = r["result"]["replace"], r["before"]["content"]["rows"][0]["cells"]
    assert r["result"]["ok"] and after["content"]["rows"][0]["cells"]["c1"] == src["c2"]
    assert src["c1"]["bindingId"] not in [b["bindingId"] for b in after["bindings"]]


def test_08_interface_refus_historique_sauvegarde_rechargement(navigateur, trame):
    context = navigateur.new_context(viewport={"width": 1600, "height": 950})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        elements = elements_de_test()
        table = elements[0]
        # Les cellules couvertes sont SANS liaison dès la création de cette fixture.
        removed = {table["content"]["rows"][2]["cells"][c]["bindingId"] for c in ["c1", "c2"]}
        table["bindings"] = [b for b in table["bindings"] if b["bindingId"] not in removed]
        for col in ["c1", "c2"]:
            table["content"]["rows"][2]["cells"][col]["bindingId"] = None
        table["content"]["rows"][2]["cells"]["c3"]["value"] = 0
        next(b for b in table["bindings"] if b["bindingId"] == "b-r3-c3").update(LIEE)
        table["style"]["cellStyles"] = {"r3": {"c1": {"bold": True}, "c3": {"italic": True, "color": "#123456"}}}
        pid = page.evaluate(CREER, elements)
        page.goto(f"{trame}/projets/{pid}")
        td(page, "r3", "c1").wait_for()
        before = el_serveur(page, pid, "el-tab")

        def command(label, first=("r3", "c1"), last=("r3", "c3")):
            td(page, *first).click()
            if last:
                td(page, *last).click(modifiers=["Shift"])
            ribbon = page.locator(".dm-workspace-ribbon")
            ribbon.get_by_role("tab", name="Disposition", exact=True).click()
            ribbon.get_by_role("button", name=label, exact=True).click()

        # Refus visible, sans écriture de cellules ni entrée d'historique.
        command("Fusionner les cellules", ("r1", "c1"), ("r1", "c2"))
        assert "liaison" in page.locator(".dm-workspace-toast").last.inner_text()
        assert el_serveur(page, pid, "el-tab") == before
        command("Fusionner les cellules")
        assert td(page, "r3", "c1").get_attribute("colspan") == "3"
        enregistrer(page)
        merged = el_serveur(page, pid, "el-tab")
        expected = copy.deepcopy(before)
        expected["content"]["merges"] = [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 3}]
        expected["content"]["rows"][3]["cells"]["c1"], expected["content"]["rows"][3]["cells"]["c3"] = expected["content"]["rows"][3]["cells"]["c3"], expected["content"]["rows"][3]["cells"]["c1"]
        expected["style"]["cellStyles"]["r3"]["c1"] = copy.deepcopy(expected["style"]["cellStyles"]["r3"]["c3"])
        assert merged == expected
        assert td(page, "r3", "c1").get_attribute("data-dm-binding-id") == "b-r3-c3"
        assert td(page, "r3", "c1").evaluate("n => getComputedStyle(n).fontStyle") == "italic"
        annuler(page)
        assert td(page, "r3", "c2").count() == 1
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == before
        annuler(page, "Control+y")
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == merged
        page.reload()
        td(page, "r3", "c1").wait_for()
        assert td(page, "r3", "c1").get_attribute("colspan") == "3"
        assert el_serveur(page, pid, "el-tab") == merged

        command("Annuler la fusion", last=None)
        assert td(page, "r3", "c2").count() == 1
        enregistrer(page)
        unmerged = el_serveur(page, pid, "el-tab")
        assert unmerged["content"]["merges"] == []
        assert unmerged["style"] == merged["style"]
        assert unmerged["bindings"][:len(before["bindings"])] == before["bindings"]
        for row, original in zip(unmerged["content"]["rows"], merged["content"]["rows"]):
            assert {c: v["value"] for c, v in row["cells"].items()} == {c: v["value"] for c, v in original["cells"].items()}
        new_ids = [unmerged["content"]["rows"][3]["cells"][c]["bindingId"] for c in ["c2", "c3"]]
        assert len(set(new_ids)) == 2 and all(new_ids)
        annuler(page)
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == merged
        annuler(page, "Control+y")
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == unmerged
        page.reload()
        td(page, "r3", "c2").wait_for()
        assert el_serveur(page, pid, "el-tab") == unmerged
    finally:
        context.close()
    assert not errors, errors
