"""T05.28 — import PowerPoint de la structure (contrat poc-2 v1.4) : slides masquées conservées avec leur contenu et
leur rendu, sections, dispositions et espaces réservés, décor, numéros de page. PPTX synthétiques ; LibreOffice
remplacé par le faux rendu des tests serveur (une image par diapositive VISIBLE du fichier reçu, comme LibreOffice).
"""
import copy
import hashlib
import io
import json

import pytest
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Emu, Pt

from tests.test_trame import PNG, _deposer, _faux_rendu, client, reglages  # noqa: F401 — fixtures serveur
from trame import conversion, lecture, magasin, projets

P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
NSP = "http://schemas.openxmlformats.org/presentationml/2006/main"
NSA = "http://schemas.openxmlformats.org/drawingml/2006/main"


def _champ_numero(zone):
    """Remplace le texte d'une zone par le seul champ « numéro de diapositive » (a:fld type=slidenum)."""
    p = zone.text_frame.paragraphs[0]._p
    for r in list(p):
        if etree.QName(r).localname in ("r", "fld"):
            p.remove(r)
    fld = etree.SubElement(p, f"{{{NSA}}}fld", id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}", type="slidenum")
    etree.SubElement(fld, f"{{{NSA}}}t").text = "‹N°›"
    p.insert(0, fld)


def _sections(pres, groupes):
    """Sections PowerPoint (p14:sectionLst) : groupes = [(nom, [rangs des diapositives])]."""
    ids = [s.get("id") for s in pres.slides._sldIdLst]
    ext_lst = pres.part._element.find(f"{{{NSP}}}extLst")
    if ext_lst is None:
        ext_lst = etree.SubElement(pres.part._element, f"{{{NSP}}}extLst")
    ext = etree.SubElement(ext_lst, f"{{{NSP}}}ext", uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}")
    liste = etree.SubElement(ext, f"{{{P14}}}sectionLst", nsmap={"p14": P14})
    for k, (nom, rangs) in enumerate(groupes):
        sec = etree.SubElement(liste, f"{{{P14}}}section", name=nom, id="{%08d-0000-0000-0000-000000000000}" % k)
        lst = etree.SubElement(sec, f"{{{P14}}}sldIdLst")
        for r in rangs:
            etree.SubElement(lst, f"{{{P14}}}sldId", id=ids[r])


def _pptx(masquees=(), sections=None, sans_decor=()) -> bytes:
    """5 diapositives « Titre et contenu » ; la disposition porte un bandeau et un numéro de page ; chaque diapositive
    a une étoile (reprise en image découpée dans le rendu) et un tableau."""
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    gabarit = pres.slide_layouts[1]
    l, h = pres.slide_width, pres.slide_height
    # décor de la disposition (python-pptx n'ajoute pas de forme à une disposition : brouillon sur une diapositive)
    brouillon = pres.slides.add_slide(pres.slide_layouts[6])
    bandeau = brouillon.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, h - h // 12, l, h // 12)
    bandeau.fill.solid()
    bandeau.fill.fore_color.rgb = RGBColor(0x1D, 0x42, 0x74)
    numero = brouillon.shapes.add_textbox(l - l // 10, h - h // 14, l // 12, h // 16)
    numero.text_frame.text = "x"
    _champ_numero(numero)
    for forme in (bandeau, numero):
        gabarit.shapes._spTree.append(copy.deepcopy(forme._element))
    rid = pres.slides._sldIdLst[-1].rId
    pres.slides._sldIdLst.remove(pres.slides._sldIdLst[-1])
    pres.part.drop_rel(rid)
    for i in range(5):
        d = pres.slides.add_slide(gabarit)
        d.shapes.title.text = f"Titre {i + 1}"
        d.placeholders[1].text_frame.text = f"Corps {i + 1}"
        if i == 1:   # espace réservé déplacé à la main : la position diffère de la disposition
            d.placeholders[1].left, d.placeholders[1].top = l // 2, h // 2
            d.placeholders[1].width, d.placeholders[1].height = l // 3, h // 4
        d.shapes.add_shape(MSO_SHAPE.STAR_5_POINT, l // 2, h // 3, l // 10, h // 10)
        t = d.shapes.add_table(2, 2, l // 20, h // 2, l // 3, h // 5).table
        t.cell(0, 0).text, t.cell(1, 0).text, t.cell(1, 1).text = "Fonds", "FUND_A", "1,5 %"
        d.shapes.add_picture(io.BytesIO(PNG), l // 20, h // 20, l // 20, h // 20)
        if i in masquees:
            d._element.set("show", "0")
        if i in sans_decor:
            d._element.set("showMasterSp", "0")
    if sections:
        _sections(pres, sections)
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


def _convertir(reglages, tmp_path, contenu, numerotation="toutes"):
    source = tmp_path / "p.pptx"
    source.write_bytes(contenu)
    (tmp_path / "copie").mkdir()
    rendus = tmp_path / "rendus"
    a_rendre = lecture.copie_rendable(source, tmp_path / "copie") if numerotation == "toutes" else source
    _faux_rendu(a_rendre, rendus)
    projet, bilan = conversion.convertir(reglages, source, rendus, "p.pptx", numerotation)
    assert projets.erreurs(projet) == []
    return projet, bilan


def _genre(diapo, kind):
    return [e for e in diapo["elements"] if e["kind"] == kind]


# -- C. slides masquées -------------------------------------------------------------------------------------

def test_plusieurs_slides_masquees_reprises_avec_leur_contenu_et_leur_rendu(reglages, tmp_path):  # noqa: F811
    projet, bilan = _convertir(reglages, tmp_path, _pptx(masquees=(1, 3)))
    slides = projet["slides"]
    assert len(slides) == 5 and [s.get("hidden", False) for s in slides] == [False, True, False, True, False]
    for s in slides:   # contenu complet sur chaque slide, masquée ou non
        assert {e["content"]["text"] for e in _genre(s, "text") if not e.get("decor")} >= {s["name"], "Corps " + s["name"].split()[-1]}
        assert len(_genre(s, "table")) == 1
        etoile = [e for e in _genre(s, "image") if "Forme" in (e["description"] or "")]
        assert len(etoile) == 1 and etoile[0]["content"]["src"].startswith("api/images/"), "étoile reprise en image depuis le rendu"
    assert bilan["masquees"] == 2 and bilan["masquees_sans_rendu"] == [] and bilan["perdus"] == 0 and bilan["en_image"] == 5


def test_ancien_rendu_sans_les_masquees_avertissement_explicite(reglages, tmp_path):  # noqa: F811
    projet, bilan = _convertir(reglages, tmp_path, _pptx(masquees=(1, 3)), numerotation="visibles")
    assert [s.get("hidden", False) for s in projet["slides"]] == [False, True, False, True, False]
    assert bilan["masquees_sans_rendu"] == [2, 4] and bilan["perdus_par_diapositive"] == {"2": 1, "4": 1}
    etoile = next(e for e in _genre(projet["slides"][1], "image") if "Forme" in (e["description"] or ""))
    assert etoile["content"]["src"] is None, "rien n'est inventé : l'emplacement reste vide"
    m = {"avertissement": None}
    magasin._signaler(m, bilan)
    assert "Diapositive(s) masquée(s) n° 2, 4" in m["avertissement"] and "2 objet(s) non modifiable(s)" in m["avertissement"]


def test_depot_complet_source_intacte_images_par_numero(client, reglages):  # noqa: F811
    contenu = _pptx(masquees=(2,))
    depot = _deposer(client, contenu, nom="Masquées.pptx").json()
    m = client.get(f"/api/depots/{depot['id']}").json()
    assert m["etat"] == "pret" and m["avertissement"] is None and m["masquees_conservees"] is True
    assert [d["image"] for d in m["diapositives"]] == [1, 2, 3, 4, 5] and [d["masquee"] for d in m["diapositives"]] == [False, False, True, False, False]
    source = reglages.depots / depot["id"] / "source.pptx"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == hashlib.sha256(contenu).hexdigest(), "source jamais modifiée"
    assert sorted(p.name for p in (reglages.depots / depot["id"]).iterdir()) == ["diapositives", "manifeste.json", "source.pptx"]
    projet = client.get(f"/api/projets/{m['projet_id']}").json()
    assert [s.get("hidden", False) for s in projet["slides"]] == [False, False, True, False, False]
    assert m["bilan"]["masquees"] == 1 and m["bilan"]["masquees_sans_rendu"] == []
    # masquer / afficher par l'atelier : enregistrement et relecture sans perte
    projet["slides"][2]["hidden"] = False
    projet["slides"][0]["hidden"] = True
    r = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Test", "base": projet["trame"]["revision"]})
    assert r.status_code == 200, r.text
    relu = client.get(f"/api/projets/{projet['projectId']}").json()
    assert [s.get("hidden") for s in relu["slides"]] == [True, None, False, None, None]
    assert [len(s["elements"]) for s in relu["slides"]] == [len(s["elements"]) for s in projet["slides"]]
    projet["slides"][1]["hidden"] = "oui"
    r = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Test", "base": relu["trame"]["revision"]})
    assert r.status_code == 422 and "hidden doit être un booléen" in r.text


def test_copie_de_rendu_ne_remplace_jamais_la_source(tmp_path):
    source = tmp_path / "p.pptx"
    source.write_bytes(_pptx(masquees=(0,)))
    with pytest.raises(lecture.ErreurLecture):
        lecture.copie_rendable(source, tmp_path)
    sans = tmp_path / "s.pptx"
    sans.write_bytes(_pptx())
    assert lecture.copie_rendable(sans, tmp_path / "x") == sans, "sans slide masquée : pas de copie"


# -- B. sections ---------------------------------------------------------------------------------------------

def test_sections_importees_et_section_vide_signalee(reglages, tmp_path):  # noqa: F811
    contenu = _pptx(masquees=(3,), sections=[("Introduction", [0, 1]), ("Vide", []), ("Marchés\tet taux", [2, 3, 4])])
    projet, bilan = _convertir(reglages, tmp_path, contenu)
    ids = [s["slideId"] for s in projet["slides"]]
    assert [(s["name"], ids.index(s["startSlideId"])) for s in projet["sections"]] == [("Introduction", 0), ("Marchés et taux", 2)]
    assert bilan["sections"] == 2 and bilan["sections_ignorees"] == ["Vide"]
    m = {"avertissement": None}
    magasin._signaler(m, bilan)
    assert "« Vide »" in m["avertissement"]


def test_sans_section_aucune_cle(reglages, tmp_path):  # noqa: F811
    projet, _ = _convertir(reglages, tmp_path, _pptx())
    assert "sections" not in projet


# -- D. dispositions, espaces réservés, décor, numéros de page --------------------------------------------

def test_dispositions_emplacements_et_decor(reglages, tmp_path):  # noqa: F811
    projet, bilan = _convertir(reglages, tmp_path, _pptx(sans_decor=(4,)))
    lay = {d["layoutId"]: d for d in projet["layouts"]}
    assert bilan["dispositions"] == 2 and len(lay) == 2
    normal = lay[projet["slides"][0]["layoutId"]]
    assert normal["name"] == "Title and Content" and normal["origin"] == "pptx"
    assert [(p["placeholderKey"], p["kind"]) for p in normal["placeholders"]] == [
        ("title-0", "text"), ("object-1", "object"), ("date-10", "text"), ("footer-11", "text"), ("slidenum-12", "text")]
    titre = normal["placeholders"][0]
    assert titre["kind"] == "text" and titre["style"]["fontSizePt"] > 20 and titre["prompt"]
    assert all(e["decor"] is True and e["locked"] is True for e in normal["decor"]) and len(normal["decor"]) == 2
    assert all(projet["slides"][i]["layoutId"] == normal["layoutId"] for i in range(4))
    variante = lay[projet["slides"][4]["layoutId"]]
    assert variante["name"].endswith("(sans décor)") and variante["decor"] == []
    assert not [e for e in projet["slides"][4]["elements"] if e.get("decor")]
    corps_cle = normal["placeholders"][1]["placeholderKey"]
    for i, s in enumerate(projet["slides"]):
        cles = {e.get("placeholderKey"): e for e in s["elements"] if e.get("placeholderKey")}
        assert cles["title-0"]["content"]["text"] == f"Titre {i + 1}" and cles[corps_cle]["content"]["text"] == f"Corps {i + 1}"
        assert not any(e.get("placeholderKey") for e in s["elements"] if e["kind"] in ("table", "chart"))
    # le corps déplacé à la main garde SA position ; la disposition garde la sienne
    deplace = next(e for e in projet["slides"][1]["elements"] if e.get("placeholderKey") == corps_cle)
    assert deplace["layout"]["x"] == pytest.approx(0.5, abs=1e-3)
    assert normal["placeholders"][1]["layout"]["x"] != pytest.approx(0.5, abs=1e-2)
    # décor de chaque slide : marqué, verrouillé, identifiants propres (jamais ceux du modèle de la disposition)
    modele = {e["elementId"] for e in normal["decor"]}
    for s in projet["slides"][:4]:
        decor = [e for e in s["elements"] if e.get("decor")]
        assert len(decor) == 2 and all(e["locked"] for e in decor) and not modele & {e["elementId"] for e in decor}


def test_numero_de_page_du_masque(reglages, tmp_path):  # noqa: F811
    projet, _ = _convertir(reglages, tmp_path, _pptx(masquees=(1,)))
    for i, s in enumerate(projet["slides"]):
        numeros = [e for e in s["elements"] if e.get("slideNumber")]
        assert len(numeros) == 1 and numeros[0]["content"]["text"] == str(i + 1) and numeros[0]["decor"] is True


def test_projet_importe_conforme_et_ancien_projet_inchange(client, reglages):  # noqa: F811
    depot = _deposer(client, _pptx(masquees=(0, 4), sections=[("A", [0, 1, 2]), ("B", [3, 4])])).json()
    m = client.get(f"/api/depots/{depot['id']}").json()
    projet = client.get(f"/api/projets/{m['projet_id']}").json()
    assert projets.erreurs(projet) == [] and len(projet["sections"]) == 2 and len(projet["layouts"]) == 1
    copie = client.post(f"/api/projets/{m['projet_id']}/dupliquer", json={"auteur": "Test"})
    assert copie.status_code == 200, copie.text   # duplication : nouvelles identités, structure intacte
    c = client.get(f"/api/projets/{copie.json()['projectId']}").json()   # la route renvoie un résumé
    assert projets.erreurs(c) == [] and [s["name"] for s in c["sections"]] == ["A", "B"]
    assert {s["sectionId"] for s in c["sections"]}.isdisjoint({s["sectionId"] for s in projet["sections"]})
    assert [s.get("hidden", False) for s in c["slides"]] == [True, False, False, False, True]
    vieux = projets.vierge("Ancien")
    assert projets.erreurs(vieux) == [] and not ({"sections", "layouts"} & set(vieux))
    assert json.dumps(vieux)   # sérialisable, aucune clé v1.4 ajoutée à un projet créé sans elles
