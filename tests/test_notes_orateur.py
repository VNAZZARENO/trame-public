"""Notes de l'orateur (slide.notes) : contrat du modèle, import PowerPoint, lecture par l'Assistant IA, verrou de
conformité et paramètres de la commande agent. PPTX synthétiques ; LibreOffice remplacé par le faux rendu des tests."""
import io

import pytest
from pptx import Presentation
from pptx.util import Emu

from tests.test_trame import _faux_rendu, reglages  # noqa: F401 — fixture serveur
from trame import conversion, lecture, projets


def _projet(**slide):
    p = projets.vierge("Notes")
    p["slides"][0].update(slide)
    return p


# -- contrat du modèle -----------------------------------------------------------------------------------------------

def test_notes_absentes_ou_texte_multiligne_acceptees():
    assert projets.erreurs(_projet()) == []
    assert projets.erreurs(_projet(notes="Contributions estimées\net hors dividendes.\tSource : Acme AM")) == []
    assert projets.erreurs(_projet(notes="é" * projets.NOTES_MAX)) == []


@pytest.mark.parametrize("notes", ["", None, 12, ["a"], "a\rb", "a\x07b", "a\x0bb", "x" * (projets.NOTES_MAX + 1)])
def test_notes_invalides_refusees(notes):
    assert any("notes" in m for m in projets.erreurs(_projet(notes=notes)))


def test_normaliser_notes():
    assert projets.normaliser_notes("  Ligne 1\r\nLigne 2\x0bsuite\x07  ") == "Ligne 1\nLigne 2\nsuite"
    assert projets.normaliser_notes(" \n\t ") is None
    assert projets.normaliser_notes(None) is None
    assert len(projets.normaliser_notes("y" * 20000)) == projets.NOTES_MAX
    assert projets.notes_valides(projets.normaliser_notes("a\r\nb\x00c"))


# -- import PowerPoint ------------------------------------------------------------------------------------------------

def _pptx_avec_notes() -> bytes:
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    s1 = pres.slides.add_slide(pres.slide_layouts[6])
    # deux paragraphes, le second avec un saut de ligne (a:br, lu « \v » par python-pptx)
    s1.notes_slide.notes_text_frame.text = "Rappel : contributions estimées\net hors dividendes.\vSource : reporting"
    pres.slides.add_slide(pres.slide_layouts[6])                                         # sans notes
    s3 = pres.slides.add_slide(pres.slide_layouts[6])
    s3.notes_slide.notes_text_frame.text = "   "                                         # notes vides
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


def _convertir(reglages, tmp_path, contenu):  # noqa: F811
    source = tmp_path / "p.pptx"
    source.write_bytes(contenu)
    (tmp_path / "copie").mkdir()
    rendus = tmp_path / "rendus"
    _faux_rendu(lecture.copie_rendable(source, tmp_path / "copie"), rendus)
    projet, _ = conversion.convertir(reglages, source, rendus, "p.pptx", "toutes")
    assert projets.erreurs(projet) == []
    return projet


def test_import_lit_les_notes(reglages, tmp_path):  # noqa: F811
    s1, s2, s3 = _convertir(reglages, tmp_path, _pptx_avec_notes())["slides"]
    assert s1["notes"].startswith("Rappel : contributions estimées\n")
    assert s1["notes"] == "Rappel : contributions estimées\net hors dividendes.\nSource : reporting"
    assert "notes" not in s2 and "notes" not in s3


# -- Assistant IA : lecture des notes ------------------------------------------------------------------------------------








