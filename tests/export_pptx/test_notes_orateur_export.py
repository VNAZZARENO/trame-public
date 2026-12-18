"""Notes de l'orateur : écrites dans le PowerPoint exporté, relues à l'import (aller-retour), absentes = aucune note."""
import io

from pptx import Presentation

from conftest import fixture_projet
from tests.test_trame import _faux_rendu
from trame import conversion, lecture, projets

NOTES = "Contributions estimées et hors dividendes.\nSource : reporting mensuel\tfin de mois"


def _exporter(client, p) -> bytes:
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text[:400]
    return rep.content


def test_export_ecrit_les_notes_et_import_les_relit(client, reglages, enregistrer, tmp_path):
    projet = fixture_projet()
    projet["slides"][0]["notes"] = NOTES
    p = enregistrer(projet)
    assert p["slides"][0]["notes"] == NOTES                    # le stockage garde la clé
    contenu = _exporter(client, p)
    pres = Presentation(io.BytesIO(contenu))
    diapos = list(pres.slides)
    assert diapos[0].has_notes_slide and diapos[0].notes_slide.notes_text_frame.text == NOTES
    assert not any(d.has_notes_slide for d in diapos[1:])      # slides sans notes : aucune page de notes

    source = tmp_path / "export.pptx"                          # aller-retour : l'import relit les mêmes notes
    source.write_bytes(contenu)
    (tmp_path / "copie").mkdir()
    _faux_rendu(lecture.copie_rendable(source, tmp_path / "copie"), tmp_path / "rendus")
    reimporte, _ = conversion.convertir(reglages, source, tmp_path / "rendus", "export.pptx", "toutes")
    assert projets.erreurs(reimporte) == []
    assert reimporte["slides"][0]["notes"] == NOTES
    assert not any("notes" in s for s in reimporte["slides"][1:])


def test_notes_invalides_refusees_a_l_enregistrement(client, enregistrer):
    p = enregistrer(fixture_projet())
    p["slides"][0]["notes"] = "a\x07b"
    put = lambda q: client.put(f"/api/projets/{q['projectId']}", json={"projet": q, "auteur": "Test", "base": q["trame"]["revision"]})  # noqa: E731
    rep = put(p)
    assert rep.status_code in (400, 422) and "notes" in rep.text, rep.text[:300]
    p["slides"][0]["notes"] = "Rappel\nligne 2"
    assert put(p).status_code == 200
