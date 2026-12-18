"""Export PowerPoint (P6-24) : modèle TRAME enregistré → plan d'export PUR (aucun python-pptx, aucune écriture).

Le plan fixe pour chaque slide les objets à écrire (cadre en EMU, rotation, groupe, décor), la stratégie de base
(E4 : conservation du PowerPoint d'origine ou présentation vierge) et TOUS les avertissements du contrôle préalable
(E3) : aucun élément n'est omis en silence. Il sert la route d'analyse et l'écrivain (export_pptx.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

EMU_PT = 12700
GENRES_ECRITS = ("text", "shape", "image", "table", "chart")   # P6-24 : text, shape, image ; P6-25 : table ; P6-26 : chart
DIAPO_DEFAUT = {"widthPt": 960, "heightPt": 540}
LIBELLES = {"text": "Zone de texte", "shape": "Forme", "image": "Image", "table": "Tableau", "chart": "Graphique"}


@dataclass
class Limites:
    """E8 : bornes configurables (config.Settings) ; valeurs initiales provisoires, à confirmer par mesure (P6-28)."""
    taille_max: int = 100 * 1024 * 1024
    image_max: int = 25 * 1024 * 1024
    slides_max: int = 500
    objets_max: int = 20000


@dataclass
class Plan:
    largeur_pt: float
    hauteur_pt: float
    mode: str                                   # « conservation » (E4) ou « vierge »
    slides: list = field(default_factory=list)  # [{slide, objets:[{el, genre, cadre, rot, groupe, decor, ecrire}], masquer_decor}]
    avertissements: list = field(default_factory=list)
    confirmations: list = field(default_factory=list)
    genres_ecrits: tuple = GENRES_ECRITS

    def signaler(self, niveau, code, message, slide_id=None, element_id=None):
        self.avertissements.append({"niveau": niveau, "code": code, "slideId": slide_id, "elementId": element_id,
                                    "message": message})

    @property
    def bloquant(self) -> bool:
        return any(a["niveau"] == "bloquant" for a in self.avertissements)


def taille_diapo(projet: dict) -> tuple[float, float, str | None]:
    """contrats.js › slideSize : taille du projet (bornes 100 à 5000 pt) ; orientation uniforme des slides appliquée.
    Renvoie (largeur, hauteur, erreur) ; formats mixtes = erreur (règle TASK 37)."""
    s = projet.get("slideSize") or {}
    ok = all(isinstance(s.get(k), (int, float)) and 100 <= s[k] <= 5000 for k in ("widthPt", "heightPt"))
    w, h = (s["widthPt"], s["heightPt"]) if ok else (DIAPO_DEFAUT["widthPt"], DIAPO_DEFAUT["heightPt"])
    tailles = set()
    for d in projet.get("slides") or []:
        o = d.get("orientation")
        sw, sh = w, h
        if (o == "portrait" and w > h) or (o == "landscape" and w < h):
            sw, sh = h, w
        tailles.add((sw, sh))
    if len(tailles) > 1:
        return w, h, "Les slides ont des orientations différentes : un PowerPoint n'a qu'une taille de slide (export mixte refusé, règle TASK 37)."
    if tailles:
        w, h = tailles.pop()
    return w, h, None


def emu(pt: float) -> int:
    return int(round(pt * EMU_PT))


def cadre(el: dict, w: float, h: float) -> tuple[int, int, int, int]:
    l = el.get("layout") or {}
    return emu(l.get("x", 0) * w), emu(l.get("y", 0) * h), max(1, emu(l.get("width", 0) * w)), max(1, emu(l.get("height", 0) * h))


def _dates_observees(el: dict) -> list[str]:
    """Dates d'observation RÉELLEMENT enregistrées sur les liaisons DataLoader de l'élément (aucune n'est inventée)."""
    dates = []
    for b in el.get("bindings") or []:
        if b.get("seriesId"):
            performance = b.get("performance")
            if isinstance(performance, dict):
                for borne in ("start", "end"):
                    o = (performance.get(borne) or {}).get("observed")
                    dates.append(o if isinstance(o, str) else None)
                continue
            o = (b.get("observation") or {}).get("observed")
            dates.append(o if isinstance(o, str) else None)
    return dates


def _jour_fr(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if isinstance(iso, str) and len(iso) >= 10 else iso


def description_automatisee(el: dict) -> str | None:
    """E5 : texte alternatif d'un objet relié au DataLoader (invisible sur la slide), sans fraîcheur inventée."""
    dates = _dates_observees(el)
    if not dates:
        return None
    connues = sorted({d for d in dates if d})
    obs = ", ".join(_jour_fr(d) for d in connues) if connues else ""
    manque = any(d is None for d in dates)
    detail = (f"Observation(s) enregistrée(s) : {obs}" if obs else "") + \
             ((" ; " if obs else "") + "date d'observation non enregistrée pour certaines valeurs" if manque else "")
    liaisons = [b for b in el.get("bindings") or [] if b.get("seriesId")]
    n = len(liaisons)
    provenance = f"{n} liaison{'s' if n != 1 else ''} DataLoader — {len(dates)} observation{'s' if len(dates) != 1 else ''}"
    if n == 1 and isinstance(liaisons[0].get("performance"), dict):
        provenance += " (début et fin)"
    return f"Données TRAME figées à l'export ({provenance}). {detail}."[:1000]


def _decor_conforme(slide: dict, disposition: dict | None) -> bool:
    """E4 : le décor de la slide est-il encore celui de sa disposition (alors le masque d'origine le dessine) ?"""
    decor = [e for e in slide.get("elements") or [] if e.get("decor")]
    modele = (disposition or {}).get("decor") or []
    if len(decor) != len(modele):
        return False

    def cle(e):
        l = e.get("layout") or {}
        return (e.get("kind"), round(l.get("x", 0), 4), round(l.get("y", 0), 4), round(l.get("width", 0), 4), round(l.get("height", 0), 4))
    return sorted(map(cle, decor)) == sorted(map(cle, modele))


def planifier(projet: dict, source_disponible: bool | None = None, limites: Limites | None = None,
              genres_ecrits: tuple = GENRES_ECRITS) -> Plan:
    """Plan d'export d'un projet ENREGISTRÉ. `source_disponible` : None si le projet n'est pas importé, sinon vrai si le
    PowerPoint d'origine du dépôt est lisible (E4)."""
    limites = limites or Limites()
    w, h, mixte = taille_diapo(projet)
    importe = projet.get("sourceKind") == "import" and bool((projet.get("trame") or {}).get("depot_id"))
    mode = "conservation" if importe and source_disponible else "vierge"
    plan = Plan(w, h, mode, genres_ecrits=genres_ecrits)
    if mixte:
        plan.signaler("bloquant", "formats-mixtes", mixte)
    if projet.get("sourceKind") == "import" and not source_disponible:
        plan.signaler("avertissement", "origine-indisponible",
                      "Le PowerPoint d'origine n'est plus disponible : l'export sera construit sur une présentation vierge "
                      "(thème, masques et dispositions d'origine perdus). Confirmez pour continuer.")
        plan.confirmations.append("origine-indisponible")
    elif mode == "conservation":
        plan.signaler("info", "conservation", "PowerPoint d'origine conservé : thème, masques et dispositions repris ; "
                      "le contenu des slides vient de TRAME.")
    dispositions = {d.get("layoutId"): d for d in projet.get("layouts") or [] if isinstance(d, dict)}
    slides = projet.get("slides") or []
    if len(slides) > limites.slides_max:
        plan.signaler("bloquant", "limite-slides", f"{len(slides)} slides : au-delà de la limite configurée ({limites.slides_max}).")
    total = 0
    for s in slides:
        sid = s.get("slideId")
        disposition = dispositions.get(s.get("layoutId"))
        decor_par_masque = mode == "conservation" and disposition is not None and _decor_conforme(s, disposition)
        avec_decor = any(e.get("decor") for e in s.get("elements") or []) or bool((disposition or {}).get("decor"))
        if mode == "conservation" and avec_decor and not decor_par_masque:
            plan.signaler("info", "decor-explicite", "Décor de la slide différent de sa disposition d'origine : il est écrit sur la slide "
                          "(graphismes du masque masqués pour cette slide).", sid)
        ps = {"slide": s, "disposition": disposition, "masquer_decor": mode == "conservation" and not decor_par_masque,
              "objets": []}
        if s.get("hidden"):
            plan.signaler("info", "slide-masquee", "Slide masquée : exportée masquée.", sid)
        for el in s.get("elements") or []:
            total += 1
            genre, eid = el.get("kind"), el.get("elementId")
            ecrire = not (el.get("decor") and decor_par_masque)
            obj = {"el": el, "genre": genre, "cadre": cadre(el, w, h), "rot": float((el.get("layout") or {}).get("rotation") or 0),
                   "groupe": el.get("groupId") or None, "decor": bool(el.get("decor")), "ecrire": ecrire,
                   "descr": description_automatisee(el)}
            if genre not in genres_ecrits:
                plan.signaler("bloquant", "genre-non-exporte",
                              f"{LIBELLES.get(genre, genre)} « {el.get('name') or eid} » : export natif pas encore disponible "
                              f"dans cette version (jamais remplacé par une image).", sid, eid)
                obj["ecrire"] = False
            elif obj["descr"]:
                plan.signaler("info", "donnees-figees", f"{LIBELLES.get(genre, genre)} « {el.get('name') or eid} » : valeurs DataLoader "
                              "figées à la dernière valeur enregistrée (aucune connexion dans PowerPoint).", sid, eid)
            lien = el.get("tableLink") if genre == "chart" else None
            etat = lien.get("status") if isinstance(lien, dict) else None
            if ecrire and isinstance(etat, dict) and etat.get("error"):   # P12-12 : jamais masqué ni remplacé en silence
                plan.signaler("avertissement", "source-tableau-indisponible",
                              f"Graphique « {el.get('name') or eid} » : données du tableau indisponibles ({etat['error']}). "
                              "Il sera exporté SANS valeurs (graphique natif vide). Confirmez pour continuer.", sid, eid)
                if "source-tableau-indisponible" not in plan.confirmations:
                    plan.confirmations.append("source-tableau-indisponible")
            ps["objets"].append(obj)
        plan.slides.append(ps)
    if total > limites.objets_max:
        plan.signaler("bloquant", "limite-objets", f"{total} objets : au-delà de la limite configurée ({limites.objets_max}).")
    return plan


def rapport(projet: dict, plan: Plan, limites: Limites) -> dict:
    """JSON du contrôle préalable (E3) : contrat d'export § 2."""
    par_genre: dict = {}
    ecrits = ecartes = 0
    for ps in plan.slides:
        for o in ps["objets"]:
            par_genre[o["genre"]] = par_genre.get(o["genre"], 0) + 1
            if o.get("resultat") == "natif":
                ecrits += 1
            elif o["ecrire"] or not o["decor"]:   # écarté par un écrivain, ou genre non exporté (bloquant)
                ecartes += 1
    return {"projectId": projet.get("projectId"), "revision": (projet.get("trame") or {}).get("revision"), "mode": plan.mode,
            "slides": len(plan.slides),
            "objets": {"total": sum(par_genre.values()), "ecrits": ecrits, "ecartes": ecartes,
                       "decorParMasque": sum(1 for ps in plan.slides for o in ps["objets"] if o["decor"] and not o["ecrire"])},
            "parGenre": par_genre, "avertissements": plan.avertissements, "confirmationsRequises": plan.confirmations,
            "exportable": not plan.bloquant,
            "limites": {"tailleMaxOctets": limites.taille_max, "imageMaxOctets": limites.image_max,
                        "slidesMax": limites.slides_max, "objetsMax": limites.objets_max}}
