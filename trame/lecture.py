"""Lecture d'un .pptx : inventaire des objets automatisables et rendu des diapositives.

L'inventaire vient de python-pptx (position de chaque graphe, tableau ou image, en fraction
de la diapositive) ; le rendu vient de LibreOffice (pptx -> pdf) puis pdftoppm (pdf -> png).
Les deux se recoupent à l'affichage : l'image sert de fond, les objets de zones cliquables.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Emu

journal = logging.getLogger(__name__)

LIBELLES = {"graphe": "Graphe", "tableau": "Tableau", "image": "Image", "objet": "Objet incorporé"}
_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
# une seule conversion LibreOffice à la fois : deux instances sur le même profil se bloquent
_verrou_rendu = threading.Lock()


class ErreurLecture(Exception):
    pass


def _repere_groupe(groupe, repere):
    """Repère des enfants d'un groupe : (origine, échelle) pour passer aux coordonnées de la diapositive."""
    (ox, oy), (ex, ey) = repere
    xfrm = groupe._element.find("p:grpSpPr/a:xfrm", {**_NS, "p": groupe._element.nsmap["p"]})
    if xfrm is None or groupe.left is None:
        return repere
    ch_off, ch_ext = xfrm.find("a:chOff", _NS), xfrm.find("a:chExt", _NS)
    if ch_off is None or ch_ext is None or not int(ch_ext.get("cx")) or not int(ch_ext.get("cy")):
        return repere
    sx, sy = groupe.width / int(ch_ext.get("cx")), groupe.height / int(ch_ext.get("cy"))
    return ((ox + ex * (groupe.left - int(ch_off.get("x")) * sx), oy + ey * (groupe.top - int(ch_off.get("y")) * sy)),
            (ex * sx, ey * sy))


def _genre(forme) -> tuple[str, str] | None:
    if getattr(forme, "has_chart", False) and forme.has_chart:
        graphe = forme.chart
        try:
            series = len(list(graphe.plots[0].series)) if len(graphe.plots) else 0
        except Exception:   # graphes que python-pptx ne sait pas détailler (cascade, carte...)
            series = 0
        nature = str(graphe.chart_type).split(".")[-1].split(" ")[0].replace("_", " ").lower()
        return "graphe", f"{nature}, {series} série{'s' if series > 1 else ''}"
    if getattr(forme, "has_table", False) and forme.has_table:
        return "tableau", f"{len(forme.table.rows)} lignes × {len(forme.table.columns)} colonnes"
    if forme.shape_type == MSO_SHAPE_TYPE.PICTURE:
        return "image", "image collée, sans données dans le fichier"
    if forme.shape_type in (MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT, MSO_SHAPE_TYPE.LINKED_OLE_OBJECT):
        return "objet", "objet incorporé (classeur ou autre)"
    return None


def _objets(formes, repere, largeur, hauteur, sortie):
    for forme in formes:
        if forme.shape_type == MSO_SHAPE_TYPE.GROUP:
            _objets(forme.shapes, _repere_groupe(forme, repere), largeur, hauteur, sortie)
            continue
        genre = _genre(forme)
        if genre is None or forme.left is None or forme.width is None:
            continue
        (ox, oy), (ex, ey) = repere
        sortie.append({
            "id": forme.shape_id, "nom": forme.name, "genre": genre[0], "detail": genre[1],
            "x": round((ox + ex * forme.left) / largeur, 5), "y": round((oy + ey * forme.top) / hauteur, 5),
            "l": round(ex * forme.width / largeur, 5), "h": round(ey * forme.height / hauteur, 5),
        })


def inventaire(chemin: Path) -> dict:
    """Diapositives et objets automatisables, positions en fraction de la diapositive (0 à 1)."""
    try:
        pres = Presentation(str(chemin))
    except Exception as exc:
        raise ErreurLecture(f"Fichier illisible comme présentation PowerPoint : {exc}") from exc
    largeur, hauteur = pres.slide_width or Emu(12192000), pres.slide_height or Emu(6858000)
    diapositives = []
    for numero, diapo in enumerate(pres.slides, start=1):
        objets: list[dict] = []
        _objets(diapo.shapes, ((0, 0), (1, 1)), largeur, hauteur, objets)
        titre = diapo.shapes.title.text_frame.text.strip() if diapo.shapes.title is not None else ""
        # une diapositive masquée est rendue à partir d'une copie où elle est affichée (copie_rendable)
        diapositives.append({"numero": numero, "titre": " ".join(titre.split())[:120],
                             "masquee": diapo._element.get("show") == "0", "image": None, "objets": objets})
    return {"largeur": int(largeur), "hauteur": int(hauteur), "diapositives": diapositives}


def copie_rendable(chemin: Path, dossier: Path) -> Path:
    """Fichier à donner à LibreOffice pour obtenir une image par diapositive, masquées comprises (T05.28).

    LibreOffice n'exporte pas les diapositives masquées (`show="0"`) : leurs objets non modifiables ne pourraient pas
    être repris en image. On rend donc une COPIE, écrite dans `dossier`, où ces diapositives sont affichées ; rien
    d'autre ne change (rendu des autres diapositives identique, vérifié pixel à pixel). Le fichier source n'est
    jamais modifié. Sans diapositive masquée : le fichier source lui-même.
    """
    try:
        pres = Presentation(str(chemin))
    except Exception as exc:
        raise ErreurLecture(f"Fichier illisible comme présentation PowerPoint : {exc}") from exc
    masquees = [d for d in pres.slides if d._element.get("show") == "0"]
    if not masquees:
        return chemin
    for diapo in masquees:
        del diapo._element.attrib["show"]
    copie = Path(dossier) / chemin.name
    if copie.resolve() == Path(chemin).resolve():
        raise ErreurLecture("Copie de rendu refusée : elle remplacerait le fichier source.")
    pres.save(str(copie))
    return copie


def rendre(chemin: Path, dossier: Path, resolution: int = 110, delai: int = 600) -> int:
    """Écrit une image par diapositive dans ``dossier`` (001.png, 002.png...) ; renvoie leur nombre."""
    soffice, pdftoppm = shutil.which("soffice"), shutil.which("pdftoppm")
    if not soffice or not pdftoppm:
        raise ErreurLecture("Rendu impossible : LibreOffice (soffice) ou pdftoppm manque sur le serveur.")
    dossier.mkdir(parents=True, exist_ok=True)
    with _verrou_rendu, tempfile.TemporaryDirectory(prefix="trame-") as tmp:
        tmp = Path(tmp)
        try:
            # profil LibreOffice jetable : n'entre pas en conflit avec une autre instance du serveur
            conversion = subprocess.run(
                [soffice, f"-env:UserInstallation={(tmp / 'profil').resolve().as_uri()}", "--headless",
                 "--convert-to", "pdf", "--outdir", str(tmp), str(chemin)],
                check=True, capture_output=True, timeout=delai)
            pdf = tmp / (chemin.stem + ".pdf")
            if not pdf.exists():
                # soffice sort en 0 même quand il n'a rien converti : le motif est sur sa sortie d'erreur
                if b"could not be loaded" in conversion.stderr:
                    # détail au journal (module Impress de LibreOffice absent : paquet libreoffice-impress) ; une phrase à l'écran
                    journal.warning("LibreOffice ne sait pas ouvrir les présentations : module Impress absent (paquet libreoffice-impress).")
                    raise ErreurLecture("Certains objets n'ont pas pu être repris en image : rendu des diapositives indisponible.")
                raise ErreurLecture("LibreOffice n'a pas produit de PDF pour cette présentation.")
            subprocess.run([pdftoppm, "-png", "-r", str(resolution), str(pdf), str(tmp / "d")],
                           check=True, capture_output=True, timeout=delai)
        except subprocess.TimeoutExpired as exc:
            raise ErreurLecture("Rendu trop long, abandonné.") from exc
        except subprocess.CalledProcessError as exc:
            raise ErreurLecture(f"Rendu en échec : {exc.stderr.decode(errors='replace')[-300:]}") from exc
        images = sorted(tmp.glob("d-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
        for rang, image in enumerate(images, start=1):
            shutil.move(str(image), dossier / f"{rang:03d}.png")
    return len(images)
