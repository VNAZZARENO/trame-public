"""P7-14 : recette transversale dans le vrai Workspace — 33 fonctions saisies en FX, oracles Python
indépendants, recalcul, cycle, Undo/Redo, sauvegarde et F5. PERF_SOURCE/PERF_YTD (source associée)
sont couverts par test_p7_batch10a_workspace (YTD) et test_p6_batch05_source."""
import json,os,sys
from pathlib import Path
from playwright.sync_api import expect
sys.path.append(str(Path(__file__).resolve().parents[1]/"contrat_poc2"))
from p7_14_oracles import CONFIG,GRID,changed,close,oracle  # noqa: E402
from test_p7_batch10a_workspace import trame,app,save,enter,value,project,cell,fx,calc  # noqa: F401,E402

ROWS=[c for c in CONFIG if c[0] not in ('PERF_SOURCE','PERF_YTD')]


def evidence(page,name,p):
    folder=os.environ.get('TRAME_P714_AUDIT')
    if folder:
        out=Path(folder)/'workspace';out.mkdir(parents=True,exist_ok=True)
        (out/(name+'.json')).write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf-8')
        page.locator('.dm-workspace-slide').screenshot(path=str(out/(name+'.png')))


def check(p,grid):
    for i,(name,*_) in enumerate(ROWS,1):
        v=value(p,i,5);assert v['formula']['state']=='valid',(name,v);close(v['value'],oracle(name,grid))


def test_33_functions_recalculate_cycle_history_save_f5(app):
    n=len(ROWS);values=[(GRID[i] if i<5 else [None]*4)+[None] for i in range(n)]
    page,pid=app([{'rows':n,'cols':5,'values':values,'layout':{'x':.04,'y':.04,'width':.9,'height':.9,'rotation':0}}])
    calc(page,True)
    for i,(_,expr,*_) in enumerate(ROWS,1):enter(page,i,5,expr)
    before=save(page,pid);check(before,GRID);evidence(page,'initial',before)
    enter(page,1,1,'101');enter(page,1,2,'0,011');after=save(page,pid)
    grid=changed(changed(GRID,'A1',101),'B1',.011);check(after,grid);evidence(page,'recalcul',after)
    page.locator('[data-ref=btnUndo]').click();page.locator('[data-ref=btnUndo]').click()
    assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();page.locator('[data-ref=btnRedo]').click()
    assert save(page,pid)['slides']==after['slides']
    k=[r[0] for r in ROWS].index('SOMME')+1
    enter(page,3,1,'=E'+str(k));expect(cell(page,k,5)).to_have_text('#CYCLE!')
    cyc=save(page,pid);assert value(cyc,k,5)['value'] is None and value(cyc,k,5)['formula']['error']=='#CYCLE!'
    evidence(page,'cycle',cyc)
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide')
    assert project(page,pid)['slides']==after['slides'];check(project(page,pid),grid)
    cell(page,1,5).click();expect(fx(page)).to_have_value(ROWS[0][1]);evidence(page,'f5',project(page,pid))
