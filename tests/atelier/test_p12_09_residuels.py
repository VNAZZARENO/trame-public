import os
from pathlib import Path
import subprocess

from playwright.sync_api import expect

from test_p12_09_contre_audit import CONFIRM, lier_c3, preparer, td, lu
from test_phase5_sidebar_donnees import ouvrir, trame, sidebar, ouvrir_sidebar_clic_droit

SOURCE = "static/js/atelier/table-data-panel.js"
BASE = "4bf38d351c22c030bb7a1aec18cb3fc7b67117ad"


def source():
    if os.environ.get("P12_09_BASE"):
        return subprocess.check_output(["git", "show", f"{BASE}:{SOURCE}"]).decode()
    return Path(SOURCE).read_text(encoding="utf-8")


def test_validation_retour_origine_puis_autre_destination(ouvrir):
    def ouvrir_base(*args, **kwargs):
        page, pid, ids = ouvrir(*args, **kwargs)
        if os.environ.get("P12_09_BASE"):
            page.route(f"**/{SOURCE}*", lambda route: route.fulfill(body=source(), content_type="application/javascript"))
            page.reload()
        return page, pid, ids

    page, pid, ids = preparer(ouvrir_base)
    before = lu(page, pid, ids[0])
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_c3(page, ids)
    page.evaluate("""() => {
        const cs = DeckMaker.catalogSeries, verify = cs.verify;
        cs.verify = (...args) => new Promise(resolve => {
            window.finishVerification = () => { cs.verify = verify; resolve(verify(...args)); };
        });
    }""")
    td(page, ids[0], 0).click()
    sidebar(page).locator("[data-act=nav-apply]").click()
    page.wait_for_function("typeof window.finishVerification === 'function'")
    td(page, ids[0], 2).click()
    td(page, ids[0], 1).click()
    page.evaluate("() => { window.finishVerification(); }")
    expect(sidebar(page)).to_have_attribute("data-step", "dates")
    expect(sidebar(page)).to_contain_text("ZZF02")
    expect(sidebar(page).locator(CONFIRM)).to_have_count(0)
    after = lu(page, pid, ids[0])
    assert len(after["bindings"]) == len(before["bindings"]) + 1
    for cell in ["c1", "c2"]:
        assert after["content"]["rows"][0]["cells"][cell] == before["content"]["rows"][0]["cells"][cell]


def test_seule_la_derniere_lecture_est_reutilisable():
    import playwright

    text = source()
    functions = text[text.index("    function trackRead("):text.index("    function dropOp(")]
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if os.name == "nt" else "node")
    subprocess.run([str(node), "-"], input=functions + """
      const assert = require('node:assert/strict');
      const op = { read: {}, readOk: {} }, sid = 'fictif';
      function start() {
        op.read[sid] = true;
        let ok, fail;
        const p = trackRead(op, sid, new Promise((a,b) => {ok = a; fail = b;}));
        return {ok: async () => {ok([]); await p;}, fail: async () => {fail(Error('panne')); await p.catch(()=>{});}};
      }
      (async () => {
        await start().ok();
        await start().fail();
        assert.equal(doneReads(op)[sid], undefined, 'la panne invalide un succès précédent');
        const slow = start(), recent = start();
        await recent.fail(); await slow.ok();
        assert.equal(doneReads(op)[sid], undefined, 'un ancien succès ne masque pas la panne');
        const failure = start(), success = start();
        await success.ok(); await failure.fail();
        assert.equal(doneReads(op)[sid], true, 'une ancienne panne ne masque pas le succès');
        assert.equal(op.read[sid], true);
        const previous = start();
        assert.equal(doneReads(op)[sid], undefined, 'la lecture en cours ne se transmet pas');
        op.read = {}; op.readOk = {};
        await previous.ok();
        assert.equal(doneReads(op)[sid], undefined, 'une lecture invalidée reste ignorée');
      })().catch(e=>{ console.error(e); process.exitCode = 1; });
    """, text=True, encoding="utf-8", check=True)
