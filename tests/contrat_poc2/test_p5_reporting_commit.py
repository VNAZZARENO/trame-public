"""P5-22 (mis à jour P11-08, arbitrage E) : l'ancien lot d'actualisation COLLECTIVE par date de reporting manuelle est supprimé ; l'API du Workspace
    le refuse désormais en bloc (même lot complet et valide) : aucune écriture, project.reportingDate inchangé (métadonnée de dernière actualisation complète
    seulement). Les garde-fous d'atomicité de l'actualisation réelle sont couverts par test_p7_cache_recalculation / final_edges et test_p11_08_workspace."""
def test_garde_fous_actualisation_atomique(workspace):
    # workspace fixture owns the sole browser/server used by this test.
    from conftest import fixture
    page = workspace(fixture("poc2_complet.json"), serveur=True)
    page.add_script_tag(url="/static/js/atelier/table-data.js")
    page.evaluate("window.TRAME_LEGACY_REPORTING_CLOCK = true")   # P10-26 : ce test rejoue l'ancien garde-fou d'actualisation collective (date de reporting = aujourd'hui)
    result = page.evaluate("""() => {
      const U=DeckMaker.utils,TD=DeckMaker.tableData,p=U.createBlankProject();
      p.reportingDate='2026-08-31';
      p.slides[0].elements=[0,1,2].map(i=>{
        const e=DMtable();e.elementId='t'+i;
        const c=e.content.rows[0].cells.c1,bid='binding-'+i;
        c.bindingId=bid;c.value=100+i;
        e.bindings=[{bindingId:bid,role:'cell',label:'cell',seriesId:'fixture_fonds|ZZF01 XX|NAV',universeId:'fixture_fonds',dateRule:{kind:'report'},observation:{requested:'2026-08-31',observed:'2026-08-31'}}];
        return e;
      });
      function DMtable(){return DeckMaker.workspace.tableStructure.create(1,1).element;}
      monter(p,true);const w=__ws,before=w.getProject();
      const targets=TD.reportingTargets(before);
      const value=x=>Object.assign({},x,{value:200,observation:{requested:'2026-07-31',observed:'2026-07-31'}});
      const req={slideId:p.slides[0].slideId,elementId:'t0',cells:[],reportingDate:'2026-07-31',reportingBase:TD.reportingSnapshot(before),reportingUpdates:targets.map(value)};
      const attempt=r=>{const answer=w.applyTableAutomation(r);return {answer,unchanged:JSON.stringify(w.getProject())===JSON.stringify(before)};};
      const partial=U.clone(req);partial.reportingUpdates.pop();
      const stale=U.clone(req);stale.reportingBase='outdated';
      const invalid=U.clone(req);invalid.reportingUpdates[1].value=null;
      const source=U.clone(req);source.reportingUpdates[1].seriesId='fixture_fonds|ZZF02 XX|NAV';
      return {partial:attempt(partial),stale:attempt(stale),invalid:attempt(invalid),source:attempt(source),valid:w.applyTableAutomation(req),after:w.getProject()};
    }""")
    for key in ("partial", "stale", "invalid", "source"):
        assert result[key]["answer"]["ok"] is False, key
        assert result[key]["unchanged"] is True, key
    assert result["valid"]["ok"] is False                               # P11-08 : plus de PIT manuel, lot refusé même complet
    assert result["after"]["reportingDate"] == "2026-08-31"             # inchangé
    assert [e["content"]["rows"][0]["cells"]["c1"]["value"] for e in result["after"]["slides"][0]["elements"]] == [100, 101, 102]   # aucune valeur modifiée
