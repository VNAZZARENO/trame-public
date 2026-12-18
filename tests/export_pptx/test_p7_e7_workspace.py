"""Vrai Workspace / API sur fixtures synthétiques, commandes existantes du ruban."""
import copy,json,os
from pathlib import Path
import pytest
from playwright.sync_api import expect
from test_export_interface import navigateur,_serveur,_ouvrir  # noqa: F401
from e7_fixture import fixture
from trame import commentaires,conversion,projets

@pytest.fixture
def scene(navigateur,tmp_path):
    srv,settings,url=_serveur(tmp_path/'data',True)
    path=fixture(tmp_path/'source.pptx');p,b=conversion.convertir(settings,path,None,path.name)
    p=commentaires.creer_import(settings,p,'Test synthétique',b['_commentaires'])
    # Une deuxième slide permet une vraie réaffectation après suppression de la première.
    draft=copy.deepcopy(p);draft['slides'].append({'slideId':'sld-e7-target','name':'Destination synthétique','background':'#FFFFFF','elements':[]})
    p=projets.enregistrer(settings,p['projectId'],draft,'Test synthétique',p['trame']['revision'])
    ctx,page,errors=_ouvrir(navigateur,url,p['projectId'])
    yield page,p,settings,url
    ctx.close();srv.should_exit=True;assert not errors,errors

def capture(page,name,settings,pid):
    out=os.environ.get('TRAME_E7_AUDIT_DIR')
    if out:
        p=Path(out)/'workspace';p.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(p/(name+'.png')))
        (p/(name+'-comments.json')).write_text(json.dumps(commentaires.lire(settings,pid),ensure_ascii=False,indent=2),encoding='utf-8')
        (p/(name+'-project.json')).write_text(json.dumps(projets.lire(settings,pid),ensure_ascii=False,indent=2),encoding='utf-8')

def open_comments(page):
    page.locator('.dm-workspace-ribbon').get_by_role('tab',name='Accueil',exact=True).click()
    page.locator('.dm-workspace-ribbon').get_by_role('button',name='Commentaires',exact=True).click()
    d=page.locator('aside.dm-comments');expect(d.locator('.dm-comment')).to_have_count(2);return d   # P9-05 : sidebar

def menu_entete(page,d,label):   # P9-05 : Annuler / Rétablir du magasin dans le « … » d'en-tête
    d.get_by_role('button',name='Autres actions sur les commentaires').click()
    page.locator('.dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item').filter(has=page.locator('.dm-workspace-menu__label',has_text=label)).first.click()

def export(page):page.locator('[data-ref=btnExport]').click()

def delete_slide(page):
    thumb=page.locator('.dm-workspace-thumb').first;thumb.click();thumb.press('Delete')
    d=page.get_by_role('dialog',name='Supprimer la slide ?',exact=True);d.get_by_role('button',name='Supprimer',exact=True).click()
    expect(page.locator('.dm-workspace-thumb')).to_have_count(1)
    page.locator('[data-ref=btnSave]').click();page.wait_for_function("!document.querySelector('.dm-workspace-savestate--dirty')")

def test_provenance_edit_reply_history_and_f5(scene):
    page,p,settings,url=scene;pid=p['projectId'];before=projets.lire(settings,pid)
    page.locator('.dm-workspace-slide [data-dm-element-id]').first.click();d=open_comments(page)
    expect(d.locator('.dm-comment-origin')).to_have_count(2)
    expect(d.locator('.dm-comment-origin').first).to_have_text('Commentaire importé du PowerPoint')
    assert d.locator('.dm-comment-origin').first.evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(238, 244, 255)'
    assert d.locator('.dm-comments__card--active').count()>=1;expect(d.locator('.dm-comment')).to_have_count(2)   # P9-05 : fil de l'objet sélectionné mis en évidence
    d.locator('.dm-comment').first.get_by_role('button',name='Modifier',exact=True).click()
    d.locator('.dm-comments__edit textarea').fill('<script>Texte modifié éè</script>')
    d.get_by_role('button',name='Enregistrer le commentaire',exact=True).click();expect(d.locator('.dm-comment-text').first).to_have_text('<script>Texte modifié éè</script>')
    assert d.locator('.dm-comment-text script').count()==0
    menu_entete(page,d,'Annuler la dernière modification de commentaire');expect(d.locator('.dm-comment-text').first).to_contain_text('Commentaire synthétique')
    menu_entete(page,d,'Rétablir la modification de commentaire');expect(d.locator('.dm-comment-text').first).to_have_text('<script>Texte modifié éè</script>')
    r=d.locator('.dm-comment-thread').first.get_by_role('textbox',name='Répondre');r.fill('Nouvelle réponse synthétique');r.press('Enter')
    expect(d.locator('.dm-comment')).to_have_count(3)
    saved=commentaires.lire(settings,pid);d.get_by_role('button',name='Fermer',exact=True).click();page.reload();page.wait_for_selector('.dm-workspace-slide')
    page.locator('.dm-workspace-ribbon').get_by_role('button',name='Commentaires',exact=True).click();d=page.locator('aside.dm-comments')
    expect(d.locator('.dm-comment')).to_have_count(3);assert commentaires.lire(settings,pid)==saved and projets.lire(settings,pid)==before
    capture(page,'provenance-edit-reply-history-f5',settings,pid)

@pytest.mark.parametrize('choice',['reassign','trameOnly','delete'])
def test_orphan_export_menu_cancel_confirm_history_and_f5(scene,choice):
    page,p,settings,url=scene;pid=p['projectId'];state=commentaires.lire(settings,pid)
    delete_slide(page);before=projets.lire(settings,pid);export(page)
    d=page.get_by_role('dialog',name='Commentaires sans diapositive active',exact=True);expect(d).to_be_visible()
    expect(d).to_contain_text('Commentaire importé du PowerPoint');expect(d).to_contain_text('Auteur synthétique')
    expect(d.get_by_role('button',name='Valider les décisions')).to_be_disabled()
    d.get_by_role('combobox',name='Traitement du commentaire 1').select_option(choice)
    d.get_by_role('button',name='Annuler',exact=True).click();assert commentaires.lire(settings,pid)==state
    export(page);d=page.get_by_role('dialog',name='Commentaires sans diapositive active',exact=True)
    d.get_by_role('combobox',name='Traitement du commentaire 1').select_option(choice)
    if choice=='reassign':d.get_by_role('combobox',name='Diapositive cible du commentaire 1').select_option('sld-e7-target')
    if choice=='delete':
        expect(d.get_by_role('button',name='Valider les décisions')).to_be_disabled()
        d.get_by_role('checkbox',name='Confirmer la suppression définitive du fil et de ses réponses').check()
    capture(page,'orphan-menu-'+choice,settings,pid)
    d.get_by_role('button',name='Valider les décisions').click()
    report=page.get_by_role('dialog',name='Contrôle avant export PowerPoint',exact=True);expect(report).to_be_visible(timeout=30000)
    report.get_by_role('button',name='Annuler',exact=True).click();after=commentaires.lire(settings,pid)
    if choice=='reassign':assert all(c['target']=={'slideId':'sld-e7-target','elementId':None} for c in after['entries'])
    elif choice=='trameOnly':assert all(c['exportDisposition']=='trameOnly' for c in after['entries'])
    else:assert not after['entries']
    # Historique de commentaire distinct de l'historique des slides ; la slide supprimée reste supprimée.
    page.locator('.dm-workspace-ribbon').get_by_role('button',name='Commentaires',exact=True).click();d=page.locator('aside.dm-comments')
    menu_entete(page,d,'Annuler la dernière modification de commentaire');expect(d.locator('.dm-comment')).to_have_count(2)
    assert commentaires.lire(settings,pid)['entries']==state['entries']
    menu_entete(page,d,'Rétablir la modification de commentaire')
    expect(d.locator('.dm-comment')).to_have_count(0 if choice=='delete' else 2)
    d.get_by_role('button',name='Fermer',exact=True).click();page.reload();page.wait_for_selector('.dm-workspace-slide')
    assert commentaires.lire(settings,pid)['entries']==after['entries'] and projets.lire(settings,pid)==before
    capture(page,'orphan-'+choice+'-f5',settings,pid)

def test_classic_format_selection_and_real_download(scene,tmp_path):
    page,p,settings,url=scene;export(page)
    d=page.get_by_role('dialog',name='Contrôle avant export PowerPoint',exact=True)
    d.get_by_role('button',name='Utiliser les commentaires classiques').click()
    d=page.get_by_role('dialog',name='Contrôle avant export PowerPoint',exact=True)
    expect(d).to_contain_text('Format classique')
    with page.expect_download() as pending:d.get_by_role('button',name='Confirmer et télécharger',exact=True).click()
    path=tmp_path/'download.pptx';pending.value.save_as(path)
    project,report=conversion.convertir(settings,path,None,path.name);assert len(report['_commentaires'])==2
    assert all(c['origin']['format']=='classic' for c in report['_commentaires'])
    assert commentaires.lire(settings,p['projectId'])['entries'][0]['target']['elementId'] is not None
    capture(page,'classic-download',settings,p['projectId'])
