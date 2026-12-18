"""Nouvelles importations PPTX : identifiants exacts et nombres financiers ordinaires."""
import hashlib
from pptx import Presentation
from pptx.util import Pt
from config import Settings
from trame import conversion, projets


def test_import_table_preserves_identifiers_and_ordinary_financial_numbers(tmp_path):
    cases=[('00123','00123'),('0000','0000'),('-00123','-00123'),
           ('12345678901234567','12345678901234567'),('9007199254740991',9007199254740991),
           ('10',10),('0,5',.5),('1 234,50',1234.5),('0',0),('4,35 %',4.35)]
    prs=Presentation();slide=prs.slides.add_slide(prs.slide_layouts[6])
    table=slide.shapes.add_table(len(cases)+1,2,Pt(20),Pt(20),Pt(650),Pt(400)).table
    table.cell(0,0).text='Cas';table.cell(0,1).text='Valeur'
    for i,(text,_) in enumerate(cases,1):table.cell(i,0).text='SYNTHETIC '+str(i);table.cell(i,1).text=text
    source=tmp_path/'synthetic.pptx';prs.save(source);original=hashlib.sha256(source.read_bytes()).hexdigest()
    settings=Settings(data_dir=tmp_path/'isolated',dataloader_url='http://127.0.0.1:9/api')
    model,_=conversion.convertir(settings,source,None,'synthetic.pptx')
    saved=projets.creer(settings,model,'Synthetic recipe');reloaded=projets.lire(settings,saved['projectId'])
    element=next(e for e in reloaded['slides'][0]['elements'] if e['kind']=='table')
    key=element['content']['columns'][1]['columnKey']
    assert [r['cells'][key]['value'] for r in element['content']['rows'][1:]]==[expected for _,expected in cases]
    assert hashlib.sha256(source.read_bytes()).hexdigest()==original
