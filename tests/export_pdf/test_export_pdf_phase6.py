"""Complément de clôture : erreurs FX visibles et refus d'un export incomplet."""
import copy
import json
import subprocess
import xml.etree.ElementTree as ET

from conftest import fixture_projet, poppler
from trame import export_pdf


def test_erreur_formule_conserve_sa_couleur_workspace(client, enregistrer, reglages, tmp_path):
    p=fixture_projet();e=copy.deepcopy(p['slides'][1]['elements'][0])
    c=e['content']['rows'][1]['cells']['c2']
    c.update(value=None,bindingId=None,formula={'expr':'=1/0','dialect':'trame-fr-1','state':'error','error':'#DIV/0!','signature':'v1:00000000'})
    p['slides']=[{**p['slides'][1],'elements':[e]}];p.pop('sections',None);p.pop('layouts',None)
    p['calculationContract']='trame-calc-1';reglages.phase6_calculations=True
    p=enregistrer(p)
    response=client.post('/api/projets/'+p['projectId']+'/export.pdf',json={'revision':p['trame']['revision']})
    assert response.status_code==200,response.text
    pdf=tmp_path/'formula-error.pdf';pdf.write_bytes(response.content)
    target=tmp_path/'layout.xml'
    subprocess.run([poppler('pdftohtml'),'-xml','-hidden',str(pdf),str(target)],check=True,capture_output=True)
    tree=ET.parse(target);fonts={n.get('id'):n.get('color') for n in tree.findall('.//fontspec')}
    colors=[fonts[n.get('font')] for n in tree.findall('.//text') if '#DIV/0!' in ''.join(n.itertext())]
    assert len(colors)==1
    # Poppler peut quantifier une composante de couleur d'un niveau (24 -> 23).
    # Cette tolérance refuse toujours le gris historique (#827d8b).
    actual=tuple(int(colors[0][i:i+2],16) for i in (1,3,5))
    assert max(abs(a-b) for a,b in zip(actual,(180,35,24)))<=1


def test_presentation_vide_refusee_explicitement(client, enregistrer):
    p=fixture_projet();p['slides']=[];p.pop('sections',None);p.pop('layouts',None)
    p=enregistrer(p);body={'revision':p['trame']['revision']}
    control=client.post('/api/projets/'+p['projectId']+'/export-pdf/controle',json=body)
    assert control.status_code==200 and not control.json()['exportable']
    assert any(x['code']=='aucune-page' for x in control.json()['avertissements'])
    assert client.post('/api/projets/'+p['projectId']+'/export.pdf',json=body).status_code==422


def test_image_invalide_ne_produit_pas_un_pdf_partiel(client, enregistrer):
    p=fixture_projet();e=p['slides'][3]['elements'][0];e['content']['src']='data:image/png;base64,AAAA'
    p=enregistrer(p);body={'revision':p['trame']['revision']}
    control=client.post('/api/projets/'+p['projectId']+'/export-pdf/controle',json=body)
    assert control.status_code==200 and not control.json()['exportable']
    assert any(x['niveau']=='bloquant' and x['elementId']==e['elementId'] for x in control.json()['avertissements'])
    assert client.post('/api/projets/'+p['projectId']+'/export.pdf',json=body).status_code==422


def test_projet_stocke_invalide_refuse_sans_pdf(client, enregistrer, reglages):
    p=enregistrer(fixture_projet());p['slides'][0]['elements'][0]['layout']['width']=-.5
    path=reglages.projets/(p['projectId']+'.json');path.write_text(json.dumps(p),encoding='utf-8')
    before=path.read_bytes()
    response=client.post('/api/projets/'+p['projectId']+'/export.pdf',json={'revision':p['trame']['revision']})
    assert response.status_code==422
    assert path.read_bytes()==before and not response.content.startswith(b'%PDF')


def test_erreur_backend_controlee_sans_chemin(client, enregistrer, monkeypatch):
    p=enregistrer(fixture_projet())
    def unavailable(*a):raise export_pdf.ExportPdfImpossible('Moteur indisponible (journal SYNTHETIC).',503)
    monkeypatch.setattr(export_pdf,'_imprimer',unavailable)
    response=client.post('/api/projets/'+p['projectId']+'/export.pdf',json={'revision':p['trame']['revision']})
    assert response.status_code==503 and response.json()['detail']=='Moteur indisponible (journal SYNTHETIC).'
