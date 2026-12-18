"""D12 / D13 — parcours DataLoader RÉEL (banc de test_panneau_donnees : serveur TRAME réel, faux DataLoader déterministe à la
frontière HTTP, vrais moteurs de liaison). Seul mécanisme existant qui change le nombre d'entrées de légende : ajouter une
série puis la relier à une série du catalogue (lecture DataLoader réelle) ; une simple actualisation ne change que les valeurs."""
from playwright.sync_api import expect

from test_panneau_donnees import atelier, trame, ouvrir_donnees, remplacer, choisir, valider, projet_serveur  # noqa: F401
from test_p10_01_composants_graphiques import noeud
from test_p10_01_d9a_dataloader import ajouter, enregistrer, graphe_de, AQ

MARK = '.dm-workspace-slide [data-legend-overflow]'


def test_dataloader_ajout_de_serie_legende_devient_trop_grande_puis_valide(atelier):  # noqa: F811
    page, ids = atelier
    gid = ids['graphe']
    # graphique bas et étroit, police 24 pt : UNE entrée tient (1 rangée), DEUX non. P10-07 D1 : la légende automatique est bornée à 30 % de la
    # hauteur (données prioritaires) → hauteur 0,3 (162 pt) pour qu'UNE rangée tienne dans ce budget avec une zone de tracé exploitable ; intention du test inchangée.
    ajouter(page, ids, "const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'); g.layout = { x: 0.04, y: 0.1, width: 0.25, height: 0.3, rotation: 0 };"
                       " g.style.showLegend = true; g.style.fontSizePt = 24; g.style.legendPosition = 'bottom'; g.style.showTitle = false;")
    assert page.locator(MARK).count() == 0                                         # 1. la légende tient
    avant = graphe_de(projet_serveur(page, ids), gid)
    couleur1 = avant['style']['seriesStyles'][avant['content']['series'][0]['seriesKey']]['color']
    ouvrir_donnees(page, gid)
    page.locator('.dm-cdp [data-act=add]').click()                                 # 2. série ajoutée puis RELIÉE par le DataLoader réel
    remplacer(page, 1)
    choisir(page, 'ZZAQ XX', AQ)
    valider(page)                                                                  # 4. la liaison / lecture réussit normalement
    expect(page.locator(MARK)).to_have_count(1)                                    # 3. la légende devient trop grande ; 5. avertissement
    g = graphe_de(enregistrer(page, ids), gid)
    assert len(g['content']['series']) == 2
    assert g['content']['series'][0] == avant['content']['series'][0] and g['bindings'][0] == avant['bindings'][0]   # 6. données, identifiants, liaison
    assert g['style']['seriesStyles'][g['content']['series'][0]['seriesKey']]['color'] == couleur1                    # couleur d'origine conservée
    assert g['bindings'][1]['seriesId'] == AQ and g['content']['series'][1]['cachedPoints']
    # 7. l'utilisateur agrandit le graphique (poignée basse) → 8. configuration valide, alerte disparue
    noeud(page, gid).click()
    h = page.locator(f'.dm-workspace-slide [data-dm-element-id="{gid}"] .dm-workspace-handle[data-dir="s"]').bounding_box()
    page.mouse.move(h['x'] + 4, h['y'] + 4); page.mouse.down(); page.mouse.move(h['x'] + 4, h['y'] + 160, steps=8); page.mouse.up()
    assert page.locator(MARK).count() == 0
    g2 = graphe_de(enregistrer(page, ids), gid)
    assert g2['content'] == g['content'] and g2['bindings'] == g['bindings'] and g2['style']['seriesStyles'] == g['style']['seriesStyles']
    page.reload()                                                                  # F5 : état valide conservé
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id] svg')
    assert page.locator(MARK).count() == 0
    assert page.locator('.dm-workspace-toast').filter(has_text='La légende ne peut pas tenir').count() <= 1   # pas de notification répétée
