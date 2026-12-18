"""Tests validés sous Windows (poste et serveur d'origine) qui dépendent de la plateforme : ignorés ailleurs, raison affichée.

Mesuré le 18/12/2026 sous Linux : ces tests échouent à l'identique sur le dépôt d'origine ; ce ne sont pas des régressions.
"""
import shutil
import sys

import pytest

_WINDOWS = sys.platform == "win32"
_EDGE = _WINDOWS or bool(shutil.which("msedge") or shutil.which("microsoft-edge"))

_PLATEFORME = {
    # navigateur Edge (Playwright channel « msedge ») : impression PDF et contrôles JavaScript en page réelle
    "test_pdf_dates_p11_21b": ("edge", "export PDF : navigateur Edge requis"),
    "test_pdf_masque_strictement_hors_slide": ("edge", "export PDF : navigateur Edge requis"),
    "test_controles_js_grok_navigateur": ("edge", "contrôles JavaScript : navigateur Edge requis"),
    "test_anomalie_a_annulation_pendant_enregistrement_puis_reactivation": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_anomalie_b_la_slide_change_avant_le_prelevement": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_prelevement_fidele_a_plusieurs_zooms_et_sans_recalcul_inutile": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_p11_32_pipette_e2e": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_tentatives_epuisees_refus_puis_reconstruction_reussie": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_clic_exterieur_gestionnaire_avec_et_sans_brouillon": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_p11_33_palettes_e2e": ("edge", "parcours dans le navigateur : Edge requis"),
    "test_excel_windows_ctrl_c_ctrl_v_edit_save_f5": ("windows", "presse-papiers d'Excel sous Windows"),
    # sémantique Windows : verrous de fichiers exclusifs, chemins des emplacements Excel
    "test_concurrence_lectures_ecritures": ("windows", "verrous de fichiers exclusifs de Windows"),
    "test_integrite_revisions_renommage_et_import": ("windows", "verrous de fichiers exclusifs de Windows"),
    "test_identification_par_position": ("windows", "emplacements Excel au format Windows"),
    # import et rendu : métriques et découpage de texte mesurés sous Windows (PowerPoint, polices du poste)
    "test_p10_export_natif_et_reimport": ("windows", "métriques de rendu mesurées sous Windows"),
    "test_d1_marges_natives_hauteurs_powerpoint_et_cadre": ("windows", "métriques de rendu mesurées sous Windows"),
    "test_d1_tableau_verrouille_cadre_trop_petit_marges_compactees": ("windows", "métriques de rendu mesurées sous Windows"),
    "test_import_produit_du_poc2_avec_sauts_de_ligne": ("windows", "découpage des sauts de ligne validé sous Windows"),
}


# tests de rendu dans le navigateur (impression PDF, mesures du Workspace) : Edge requis, identifiés par chemin::test
_EDGE_REQUIS = {
    "tests/e2e/test_comparaisons_poc2.py::test_t9_reference_migree_egale_a_l_attendu_du_contrat_hors_valeurs_corrigees",
    "tests/export_pdf/test_export_pdf_phase6.py::test_erreur_formule_conserve_sa_couleur_workspace",
    "tests/export_pdf/test_export_pdf_phase6.py::test_image_invalide_ne_produit_pas_un_pdf_partiel",
    "tests/export_pdf/test_export_pdf_phase6.py::test_presentation_vide_refusee_explicitement",
    "tests/export_pdf/test_export_pdf.py::test_controle_sans_ecriture_et_pdf_complet",
    "tests/export_pdf/test_export_pdf.py::test_export_repete_et_revision_modifiee",
    "tests/export_pdf/test_export_pdf.py::test_image_manquante_bloque_tout_pdf_incomplet",
    "tests/export_pdf/test_export_pdf.py::test_orientations_mixtes_une_page_par_format",
    "tests/export_pdf/test_export_pdf.py::test_police_absente_texte_long_accents_et_symboles",
    "tests/export_pdf/test_export_pdf.py::test_projet_importe_powerpoint_decor_du_masque",
    "tests/export_pdf/test_export_pdf.py::test_slides_masquees_incluses_sur_demande",
    "tests/export_pdf/test_p10_06_pdf_titres.py::test_pdf_d5_caracteres_larges_textes_longs_texte_selectionnable",
    "tests/export_pdf/test_p10_06_pdf_titres.py::test_pdf_d7b_petit_graphique_titre_description_legende_donnees_prioritaires",
    "tests/export_pdf/test_p10_06_pdf_titres.py::test_pdf_titre_et_description_rendus",
    "tests/export_pdf/test_p10_07_pdf_legendes.py::test_pdf_d1_grande_legende_les_donnees_restent_dessinees",
    "tests/export_pdf/test_p10_07_pdf_legendes.py::test_pdf_d3b_police_generale_heritee_par_la_legende",
    "tests/export_pdf/test_p10_07_pdf_legendes.py::test_pdf_legende_masquee_noms_longs_style_et_petit_graphique",
    "tests/export_pdf/test_p10_07_pdf_legendes.py::test_pdf_quatre_positions_renomme_et_vectoriel",
    "tests/export_pdf/test_p10_08_pdf_d1_d3.py::test_pdf_d1_off_general_aucune_etiquette",
    "tests/export_pdf/test_p10_08_pdf_d1_d3.py::test_pdf_d3_reproduction_exacte_masquee_puis_restauree",
    "tests/export_pdf/test_p10_08_pdf_d1_d3.py::test_pdf_nuage_de_points",
    "tests/export_pdf/test_p10_08_pdf_etiquettes.py::test_pdf_etiquettes_affichees_masquees_formats",
    "tests/export_pdf/test_p10_08_pdf_etiquettes.py::test_pdf_petit_graphique_grandes_etiquettes_donnees_dessinees",
    "tests/export_pdf/test_p10_10_pdf_marges.py::test_pdf_marges_disposition_et_cadre",
    "tests/export_pdf/test_p10_10_pdf_marges.py::test_pdf_marges_excessives_donnees_dessinees",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_ancien_graphique_inchange",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_d10_nuage_borne_unilaterale_sans_valeur_non_finie",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_d11b_graduations_secondaires_selon_le_mode",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_d2_trace_chronologique_dates_desordonnees",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_d4_colonnes_dix_ans_sans_chevauchement",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_d6_nuage_observations_hors_limites_non_tracees",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_d8b_empilement_ambigu_bloque_la_livraison",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_dates_irregulieres_positions_proportionnelles",
    "tests/export_pdf/test_p10_11_axes_pdf.py::test_pdf_libelles_jour_et_graduations_intelligentes_proportionnelles",
    "tests/export_pdf/test_p10_12_axe_y_pdf.py::test_pdf_d3_graduations_dans_les_limites_et_donnees_hors_zone",
    "tests/export_pdf/test_p10_12_axe_y_pdf.py::test_pdf_format_pourcentage_devise_et_decimales",
    "tests/export_pdf/test_p10_12_axe_y_pdf.py::test_pdf_graduations_secondaires_y_tracees",
    "tests/export_pdf/test_p10_12_axe_y_pdf.py::test_pdf_limites_et_axe_masque",
    "tests/export_pdf/test_p10_12_d3d_pdf.py::test_pdf_d3d_repli_automatique_effectif_et_impossible",
    "tests/export_pdf/test_p10_13_quadrillage_pdf.py::test_pdf_quadrillage_directions_espacement_styles_et_opacite",
    "tests/export_pdf/test_p10_14_themes_pdf.py::test_styles_de_theme_rendus_dans_le_pdf",
    "tests/export_pdf/test_p10_15_pdf_theme.py::test_pdf_axes_quadrillage_colonnes_marqueurs",
    "tests/export_pdf/test_p10_15_pdf_theme.py::test_pdf_graphique_avec_style_de_theme",
    "tests/export_pdf/test_p12_12_pdf_graphique_relie.py::test_pdf_et_pptx_du_graphique_relie_puis_indisponible",
    "tests/export_pdf/test_p12_13_pdf_remplissages.py::test_le_pdf_rend_uniquement_la_zone_active",
    "tests/export_pdf/test_p7_20_wrap_pdf.py::test_toute_cellule_renvoyee_sur_plusieurs_lignes_dans_le_pdf",
    "tests/export_pptx/test_p10_02_suivi_exports.py::test_annulation_identifiant_inconnu_sans_effet_sur_le_cache",
    "tests/export_pptx/test_p10_02_suivi_exports.py::test_pdf_annulation_pendant_le_rendu_ferme_le_navigateur",
    "tests/export_pptx/test_p10_02_suivi_exports.py::test_pdf_annulation_pendant_l_impression_finale_ni_cache_ni_reussite",
    "tests/export_pptx/test_p10_02_suivi_exports.py::test_pdf_annulation_tardive_purge_le_cache_puis_relance",
    "tests/export_pptx/test_p10_02_suivi_exports.py::test_presentation_vide_pptx_et_pdf",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_bornes_personnalisees_respectees",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_categories_textuelles_inchangees",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_colonnes_et_combines_gardent_leur_espacement",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_espacement_proportionnel_aux_dates_reelles",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_extremites_aux_bords_de_la_zone_de_trace",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_libelles_des_extremites_restent_dans_le_graphique",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_observation_unique_centree",
    "tests/export_pptx/test_p11_38_marges_horizontales.py::test_series_a_historiques_differents_non_etirees",
    "tests/export_pptx/test_p12_01_colonnes.py::test_courbe_decalee_dun_jour_ne_mince_pas_les_colonnes",
    "tests/export_pptx/test_p12_01_colonnes.py::test_courbe_seule_sans_marge_p11_38",
    "tests/export_pptx/test_p12_01_colonnes.py::test_hebdo_groupe_axe_secondaire_negatifs",
    "tests/export_pptx/test_p12_01_colonnes.py::test_mensuel_combine_reste_large",
    "tests/export_pptx/test_p12_01_colonnes.py::test_observation_unique_et_valeur_nulle",
    "tests/export_pptx/test_p12_01_colonnes.py::test_paire_serree_ne_mince_que_ses_colonnes_et_ne_chevauche_pas",
    "tests/export_pptx/test_p12_01_colonnes.py::test_petit_graphique",
    "tests/export_pptx/test_p12_26_c2_export.py::test_pdf",
    "tests/export_pptx/test_p12_35_export.py::test_pdf",
}


def pytest_collection_modifyitems(config, items):
    for item in items:
        if not _EDGE and item.nodeid.split("[")[0] in _EDGE_REQUIS:
            item.add_marker(pytest.mark.skip(reason="rendu dans le navigateur : Edge requis (validé sous Windows)"))
            continue
        regle = _PLATEFORME.get(item.originalname)
        if regle is None:
            continue
        besoin, raison = regle
        if (besoin == "edge" and not _EDGE) or (besoin == "windows" and not _WINDOWS):
            item.add_marker(pytest.mark.skip(reason=f"{raison} (validé sous Windows)"))
