"""P10-13 clôture — D1 (le menu Quadrillage utilise l'échelle EFFECTIVE du moteur : empilement, fenêtre de dates, barres) et D2 (lignes
intermédiaires temporelles indisponibles, réglage conservé, même décision menu / rendu), plus vérifications ergonomiques ciblées (fenêtre
réduite, zooms 75 / 100 / 150 %, mode sombre, accès à Par défaut / Terminé)."""
import json

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_p10_11_echelle_temporelle import cap
from test_p10_11_menu_axes import element, enregistrer
from test_p10_11_complements import poser
from test_p5_batch6_darkmode import theme
from test_p10_13_quadrillage import GM, EID, ouvrir, ctl, fermer, lignes, de, dans_zone


def empile(page, pid, valeurs, typ="column", pas=3, extra=None):
    """Deux séries empilées (valeurs[k] = points de la série k), intervalle principal personnalisé, aucune limite manuelle."""
    def fn(e):
        e["content"]["chartType"] = typ
        base = e["content"]["series"][0]
        xs = [p["x"] for p in base["cachedPoints"]][:len(valeurs[0])]
        e["content"]["series"] = [dict(base, seriesKey=f"s{k + 1}", cachedPoints=[{"x": x, "y": v} for x, v in zip(xs, vals)]) for k, vals in enumerate(valeurs)]
        e["bindings"] = e["bindings"][:1] * 0 + [dict(e["bindings"][0], bindingId=f"b{k}") for k in range(len(valeurs))]
        for k, s in enumerate(e["content"]["series"]):
            s["bindingId"] = f"b{k}"
        e["style"]["seriesStyles"] = {f"s{k + 1}": {"color": ["#2A78D6", "#1BAF7A"][k % 2]} for k in range(len(valeurs))}
        e["style"].pop("axisY2", None)
        e["style"]["stacking"] = "stacked"
        e["style"]["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}, "ticks": {"majorStep": pas, "minorMode": "none"}}
        e["style"]["gridlines"] = {"value": {"minor": True}}
        if extra:
            extra(e)
    poser(page, pid, EID, fn)


def test_d1_empile_menu_et_moteur_meme_echelle(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    empile(page, pid, [[2.0, 1.0], [2.0, 1.0]])                                                   # cas du contre-audit : totaux 4 et 2, pas 3
    g = lignes(page)
    mineures = sorted(l["y1"] for l in de(g, "value", True))
    principales = sorted(l["y1"] for l in de(g, "value"))
    assert len(principales) == 3 and len(mineures) == 2, (principales, mineures)                  # échelle 0 à 6 : 1,5 et 4,5
    assert all(abs(m - (a + b) / 2) < 0.02 for m, a, b in zip(mineures[::-1], principales[::-1], principales[::-1][1:]))
    ouvrir(page)
    assert not ctl(page, "h-minor").is_disabled()                                                  # V88 : indisponible à tort (échelle 0 à 2)
    ctl(page, "h-minor").check() if not ctl(page, "h-minor").is_checked() else None
    cap(page, "P10-13_D1_empile_menu")
    fermer(page)
    # empilement à 100 %, valeurs positives et négatives empilées, barres horizontales : décision du menu = lignes réellement dessinées
    def pct(e): e["style"]["stacking"] = "percent"
    for nom, valeurs, typ, extra in (("pct", [[2.0, 1.0], [2.0, 1.0]], "column", pct), ("signes", [[2.0, -1.0], [-1.0, 3.0]], "column", None), ("barres", [[2.0, 1.0], [2.0, 1.0]], "bar", None)):
        empile(page, pid, valeurs, typ=typ, pas=3 if nom != "pct" else 25, extra=extra)
        dessinees = len(de(lignes(page), "value", True))
        ouvrir(page)
        dispo = not ctl(page, "h-minor" if typ != "bar" else "v-minor").is_disabled()
        fermer(page)
        assert dispo == (dessinees > 0), (nom, dispo, dessinees)                                   # même source de vérité
    st = element(enregistrer(page, pid), EID)["style"]
    assert st["axisY"]["ticks"] == {"majorStep": 25, "minorMode": "none"} or st["axisY"]["ticks"]["majorStep"] in (3, 25)   # réglages d'axe non modifiés par le menu


def test_d1_fenetre_de_dates_et_actualisation_d_amplitude(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")

    def fenetre(e):
        e["content"]["chartType"] = "line"
        e["content"]["series"] = e["content"]["series"][:1]
        e["bindings"] = e["bindings"][:1]
        e["style"]["seriesStyles"] = {k: v for k, v in e["style"]["seriesStyles"].items() if k == e["content"]["series"][0]["seriesKey"]}
        e["style"].pop("axisY2", None)
        xs = ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]
        e["content"]["series"][0]["cachedPoints"] = [{"x": x, "y": v} for x, v in zip(xs, [1.0, 2.0, 2.0, 900.0])]
        e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "date", "decimals": 0, "currency": None}, "timeScale": "index", "max": "2026-03-31"}
        e["style"]["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}, "ticks": {"majorStep": 1, "minorMode": "none"}}
        e["style"]["gridlines"] = {"value": {"minor": True}}
    poser(page, pid, EID, fenetre)                                                                 # la valeur 900 sort de la fenêtre : échelle 0 à 2
    dessinees = len(de(lignes(page), "value", True))
    assert dessinees == 1, dessinees                                                               # courbe sans zéro : échelle 1 à 2 → 1,5 (900 hors fenêtre)
    ouvrir(page)
    assert not ctl(page, "h-minor").is_disabled()                                                  # le menu voit la même échelle que le moteur
    fermer(page)
    poser(page, pid, EID, lambda e: e["style"]["axisX"].pop("max"))                                # 900 visible : échelle 0 à 900, intervalle 1 → trop de graduations
    nb = len(de(lignes(page), "value", True))
    ouvrir(page)
    assert ctl(page, "h-minor").is_disabled() == (nb == 0)
    fermer(page)


def test_d2_temporel_intermediaires_indisponibles_menu_rendu_coherents(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    G = {"category": {"show": True, "minor": True}}
    poser(page, pid, EID, lambda e: (e["style"].__setitem__("axisX", {**e["style"].get("axisX", {}), "timeScale": "time",
                                     "ticks": {"majorStep": 1, "majorUnit": "months", "minorStep": 15, "minorUnit": "days"}}), e["style"].__setitem__("gridlines", G)))
    g = lignes(page)
    assert de(g, "category") and not de(g, "category", True)                                       # principales conservées, aucune intermédiaire
    ouvrir(page)
    assert ctl(page, "v-minor").is_disabled() and "fidélité de l’export PowerPoint" in ctl(page, "v-minor").locator("xpath=..").get_attribute("title")
    assert "non appliqué" in page.locator(f"{GM} [data-dm-grid=v-minor-hint]").inner_text()
    fermer(page)
    st = element(enregistrer(page, pid), EID)["style"]
    assert st["gridlines"] == G and st["axisX"]["ticks"]["minorStep"] == 15                       # réglage et graduations de l'axe conservés
    # même configuration sans axe visible
    poser(page, pid, EID, lambda e: e["style"]["axisX"].__setitem__("show", False))
    assert not de(lignes(page), "category", True)
    cap(page, "P10-13_D2_temporel_indisponible")


def test_ergonomie_fenetre_zoom_et_mode_sombre(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    resultats = {}
    for nom, (w, h), zoom in (("standard", (1600, 900), 1), ("reduite", (900, 600), 1), ("zoom75", (1600, 900), 0.75), ("zoom150", (1600, 900), 1.5), ("petite_zoom150", (900, 600), 1.5)):
        # zoom navigateur N % = fenêtre de (largeur / N, hauteur / N) pixels CSS (le zoom CSS « body » n'est pas un vrai zoom navigateur)
        page.set_viewport_size({"width": int(w / zoom), "height": int(h / zoom)})
        ouvrir(page)
        m = page.locator(GM).bounding_box()
        vw, vh = page.evaluate("[innerWidth, innerHeight]")
        ctl(page, "done").scroll_into_view_if_needed()                                              # défilement du menu si besoin
        boutons = [ctl(page, k).bounding_box() for k in ("reset", "done")]
        dans = all(b and b["x"] >= -1 and b["y"] >= -1 and b["x"] + b["width"] <= vw + 1 and b["y"] + b["height"] <= vh + 1 for b in boutons)
        resultats[nom] = {"viewport_css": [vw, vh], "zoom": zoom, "menu": m, "boutons_dans_la_fenetre": dans}
        assert dans and m["x"] >= -1 and m["x"] + m["width"] <= vw + 1, (nom, m, boutons, vw, vh)       # accessibles, menu dans la fenêtre
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), nom           # aucun débordement horizontal de la page
        cap(page, f"P10-13_ergonomie_{nom}")
        fermer(page)
    page.set_viewport_size({"width": 1600, "height": 900})
    theme(page, True)                                                                               # commandes désactivées lisibles en mode sombre
    ouvrir(page)
    contraste = page.evaluate("""() => { const c = document.querySelector(".dm-workspace-menu--grid [data-dm-grid=h-every]"), g = getComputedStyle(c), f = getComputedStyle(document.querySelector(".dm-workspace-menu--grid"));
      const rgb = s => s.match(/[\\d.]+/g).slice(0, 3).map(Number), lum = a => { const k = a.map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2]; };
      const a = lum(rgb(g.color)), b = lum(rgb(f.backgroundColor)); return { desactive: c.disabled, color: g.color, fond: f.backgroundColor, ratio: (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) }; }""")
    resultats["sombre_desactive"] = contraste
    cap(page, "P10-13_ergonomie_sombre_desactive")
    fermer(page)
    theme(page, False)
    assert contraste["desactive"] and contraste["ratio"] >= 1.6, contraste                          # désactivé mais encore lisible (non nul)
    import os, pathlib
    if os.environ.get("TRAME_P10_PREUVES"):
        d = pathlib.Path(os.environ["TRAME_P10_PREUVES"]) / "ergonomie"
        d.mkdir(parents=True, exist_ok=True)
        (d / "mesures_ergonomie.json").write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
