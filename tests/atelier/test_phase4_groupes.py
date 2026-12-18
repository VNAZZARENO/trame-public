"""Deux parcours ciblés des groupes plats, sur vraie API et gestes Edge."""
import copy
import math
from playwright.sync_api import expect
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test
from test_tableaux_excel import onglet
from test_personnalisation import annuler
from test_bordures_visibles_task07 import zoom
from trame import projets


def menu(p, name):
    onglet(p, 'Accueil')
    p.locator('.dm-workspace-ribbon').get_by_role('button', name='Organiser', exact=True).click()
    p.get_by_role('menuitem', name=name, exact=True).click()


def node(p, eid):
    return p.locator('.dm-workspace-slide [data-dm-element-id="' + eid + '"]')


def all_elements(s, pid):
    return {e['elementId']: e for e in s.project(pid)['slides'][0]['elements']}


def select(p, ids):
    p.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    for eid in ids:
        node(p, eid).click(position={'x':15,'y':15}, modifiers=['Control'])


def test_groupe_geometrie_copie_verrou_et_persistance(final_scene):
    s, p = final_scene, final_scene.page
    s.create([])
    base = p.evaluate("() => ['shape','text','image','shape'].map(k=>DeckMaker.utils.createElement(k))")
    a, text, image, voisin = base
    a['elementId']='forme'; text['elementId']='texte'; image['elementId']='image'; voisin['elementId']='voisin'
    table, chart = elements_de_test()[:2]
    table['content']['merges']=[{'rowKey':'r3','columnKey':'c2','rowSpan':1,'colSpan':2}]
    removed=table['content']['rows'][2]['cells']['c3']['bindingId']
    table['bindings']=[b for b in table['bindings'] if b['bindingId']!=removed]
    table['content']['rows'][2]['cells']['c3']['bindingId']=None
    elements=[a,text,table,chart,image,voisin]
    layouts=[(.28,.27,.1,.08),(.41,.27,.2,.08),(.28,.42,.25,.3),(.56,.42,.15,.15),(.56,.60,.15,.12),(.05,.05,.1,.08)]
    for e, box in zip(elements, layouts): e['layout'].update(dict(zip(['x','y','width','height'],box)))
    pid=s.create(elements); before=all_elements(s,pid); ids=[e['elementId'] for e in elements[:5]]
    select(p,ids);menu(p,'Grouper');s.save(); grouped=all_elements(s,pid)
    gid=grouped['forme']['groupId'];assert all(grouped[id]['groupId']==gid for id in ids)
    assert grouped['voisin']==before['voisin']
    expect(p.locator('.dm-group-frame')).to_be_visible()
    # Une sélection future d'un seul membre reprend le paquet entier.
    p.locator('.dm-workspace-canvas').click(position={'x':5,'y':5});node(p,'forme').click(position={'x':15,'y':15})
    expect(p.locator('.dm-workspace-slide .dm-workspace-el--selected')).to_have_count(5)
    p.keyboard.press('ArrowRight');s.save(); moved=all_elements(s,pid)
    for eid in ids: assert math.isclose(moved[eid]['layout']['x']-grouped[eid]['layout']['x'],.005,abs_tol=1e-7)
    b=node(p,'forme').bounding_box();p.mouse.move(b['x']+b['width']/2,b['y']+b['height']/2);p.keyboard.down('Alt');p.mouse.down();p.mouse.move(b['x']+b['width']/2+12,b['y']+b['height']/2+8,steps=6);p.mouse.up();p.keyboard.up('Alt');s.save()
    dragged=all_elements(s,pid)
    shifts=[(dragged[eid]['layout']['x']-moved[eid]['layout']['x'],dragged[eid]['layout']['y']-moved[eid]['layout']['y']) for eid in ids]
    assert all(math.isclose(x,shifts[0][0],abs_tol=1e-7) and math.isclose(y,shifts[0][1],abs_tol=1e-7) for x,y in shifts)
    assert shifts[0][0]>0 and shifts[0][1]>0
    moved=dragged
    # Rotation physique de 90 degrés autour du centre commun, indépendante du ratio 16:9.
    sx=s.project(pid)['slideSize'];W,H=sx['widthPt'],sx['heightPt']
    x0=min(moved[i]['layout']['x']*W for i in ids);x1=max((moved[i]['layout']['x']+moved[i]['layout']['width'])*W for i in ids)
    y0=min(moved[i]['layout']['y']*H for i in ids);y1=max((moved[i]['layout']['y']+moved[i]['layout']['height'])*H for i in ids);cx,cy=(x0+x1)/2,(y0+y1)/2
    menu(p,'Pivoter de 90° à droite');s.save();rotated=all_elements(s,pid)
    for eid in ids:
        l=moved[eid]['layout']; r=rotated[eid]['layout']; ex=cx-((l['y']+l['height']/2)*H-cy);ey=cy+((l['x']+l['width']/2)*W-cx)
        assert math.isclose((r['x']+r['width']/2)*W,ex,abs_tol=1e-5)
        assert math.isclose((r['y']+r['height']/2)*H,ey,abs_tol=1e-5)
        assert r['rotation']==90
    handle=p.locator('[data-group-dir=se]');b=handle.bounding_box()
    p.mouse.move(b['x']+5,b['y']+5);p.mouse.down();p.mouse.move(b['x']+12,b['y']+12,steps=4);p.keyboard.press('Escape');p.mouse.up();s.save();assert all_elements(s,pid)==rotated
    b=handle.bounding_box();frame=p.locator('.dm-group-frame').bounding_box()
    p.mouse.move(b['x']+b['width']/2,b['y']+b['height']/2);p.mouse.down();p.mouse.move(b['x']+b['width']/2+frame['width']*.04,b['y']+b['height']/2+frame['height']*.04,steps=8);p.mouse.up()
    s.save();scaled=all_elements(s,pid)
    assert scaled['forme']['layout']['width']>rotated['forme']['layout']['width']
    for eid in ids:
        assert scaled[eid]['content']==before[eid]['content'] and scaled[eid]['bindings']==before[eid]['bindings']
        assert scaled[eid]['style']==before[eid]['style']
    assert scaled['voisin']==before['voisin']
    s.capture('t0521_groupe_rotation_taille')
    annuler(p);s.save();assert all_elements(s,pid)==rotated
    annuler(p,'Control+y');s.save();assert all_elements(s,pid)==scaled
    node(p,'forme').click(position={'x':15,'y':15})
    # Une réduction extrême est refusée au relâcher, sans cacher le tableau.
    h=p.locator('[data-group-dir=se]').bounding_box();f=p.locator('.dm-group-frame').bounding_box()
    p.mouse.move(h['x']+5,h['y']+5);p.mouse.down();p.mouse.move(f['x']+f['width']*.15,f['y']+f['height']*.15,steps=6);p.mouse.up()
    s.save();assert all_elements(s,pid)==scaled
    menu(p,'Dissocier');s.save();assert all('groupId' not in all_elements(s,pid)[id] for id in ids)
    node(p,'forme').click(position={'x':15,'y':15});menu(p,'Regrouper');s.save()
    regrouped=all_elements(s,pid);assert regrouped['forme']['groupId']!=gid
    p.keyboard.press('Control+c');p.keyboard.press('Control+v');s.save();copied=all_elements(s,pid)
    new=[e for id,e in copied.items() if id not in regrouped];assert len(new)==5
    assert len({e['groupId'] for e in new})==1 and new[0]['groupId']!=regrouped['forme']['groupId']
    copied_table=next(e for e in new if e['kind']=='table')
    assert [b['seriesId'] for b in copied_table['bindings']]==[b['seriesId'] for b in before['el-tab']['bindings']]
    assert not set(b['bindingId'] for b in copied_table['bindings']) & set(b['bindingId'] for b in before['el-tab']['bindings'])
    p.keyboard.press('Delete');s.save();assert len(all_elements(s,pid))==6
    annuler(p);s.save();assert all_elements(s,pid)==copied
    menu(p,'Verrouiller la position et la taille');s.save();locked=all_elements(s,pid)
    assert all(locked[e['elementId']]['locked'] for e in new)
    expect(p.locator('.dm-group-handle')).to_have_count(0)
    node(p,new[0]['elementId']).click(position={'x':15,'y':15})
    p.keyboard.press('ArrowRight');p.keyboard.press('Delete');s.save();assert all_elements(s,pid)==locked
    menu(p,'Déverrouiller');s.save();p.reload();node(p,'forme').click(position={'x':15,'y':15})
    expect(p.locator('.dm-workspace-slide .dm-workspace-el--selected')).to_have_count(5)
    s.capture('t0521_groupes_recharges')


def test_groupes_connecteurs_et_contrat(final_scene):
    s,p=final_scene,final_scene.page;s.create([])
    els=p.evaluate("() => {const U=DeckMaker.utils,R=DeckMaker.workspace.render;const a=U.createElement('shape'),b=U.createElement('shape'),c=U.createElement('shape');a.elementId='a';b.elementId='b';c.elementId='lien';a.layout={x:.3,y:.35,width:.1,height:.12,rotation:0};b.layout={x:.55,y:.55,width:.1,height:.12,rotation:0};c.content={shapeType:'connector',connector:{route:'straight',start:{elementId:'a',site:'right',exit:'right',x:0,y:0},end:{elementId:'b',site:'left',exit:'left',x:1,y:1}}};c.style={fill:null,stroke:'#24528F',strokeWidthPt:1};R.connectors.place(c,R.connectors.anchor(a,'right').point,R.connectors.anchor(b,'left').point);return[a,b,c];}")
    pid=s.create(els);select(p,['a','b','lien']);menu(p,'Grouper');s.save();before=all_elements(s,pid)
    menu(p,'Pivoter de 90° à droite');s.save();after=all_elements(s,pid)
    assert after['lien']['content']['connector']['start']['elementId']=='a'
    assert after['lien']['content']['connector']['end']['elementId']=='b'
    assert after['lien']['layout']!=before['lien']['layout']
    p.keyboard.press('Control+d');s.save();copies=all_elements(s,pid)
    new=[e for id,e in copies.items() if id not in before];ids={e['elementId'] for e in new};connector=next(e for e in new if e['content'].get('shapeType')=='connector')
    assert connector['content']['connector']['start']['elementId'] in ids
    assert connector['content']['connector']['end']['elementId'] in ids
    s.capture('t0521_connecteurs')
    snapshot=all_elements(s,pid)
    for scale in [.75,1.5]:zoom(p,scale)
    p.set_viewport_size({'width':900,'height':700});s.capture('t0521_petite_fenetre')
    s.save();assert all_elements(s,pid)==snapshot
    model=s.project(pid)
    for mutation in ['seul','noncontigu','id_invalide','autre_slide','prototype']:
        c=copy.deepcopy(model);members=c['slides'][0]['elements'][:3]
        if mutation=='seul':members[1].pop('groupId');members[2].pop('groupId')
        elif mutation=='noncontigu':members[1].pop('groupId')
        elif mutation=='id_invalide':members[0]['groupId']={}
        elif mutation=='autre_slide':
            slide=copy.deepcopy(c['slides'][0]);slide['slideId']='autre';slide['elements']=[]
            for i,e in enumerate(members):z=copy.deepcopy(e);z['elementId']='autre-'+str(i);z['content']={'shapeType':'rect'};slide['elements'].append(z)
            c['slides'].append(slide)
        else:
            for e in members:e['groupId']='__proto__'
        js=p.evaluate('p=>DeckMaker.utils.validateProject(p).ok',c);py=not projets.erreurs(c)
        assert js==py==(mutation=='prototype')
        if not js:assert p.request.put(s.url+'/api/projets/'+pid,data={'projet':c,'base':model['trame']['revision'],'auteur':'Test'}).status==422
    duplicate=projets.copie(model);assert not projets.erreurs(duplicate)
    old_gids={e.get('groupId') for e in model['slides'][0]['elements']};assert not old_gids & {e.get('groupId') for e in duplicate['slides'][0]['elements']}
