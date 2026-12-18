"""Aides communes aux tests du ruban (navigateur) : palette de couleurs intégrée (retour utilisateur du 20/10)."""

RUBAN = ".dm-workspace-ribbon"


def ouvrir_palette(page, libelle):
    """Flèche du bouton de couleur `libelle` : ouvre la palette intégrée et la renvoie."""
    page.locator(RUBAN).get_by_role("button", name=f"{libelle} : choisir une couleur", exact=True).click()
    palette = page.locator(".dm-palette")
    palette.wait_for()
    return palette


def choisir_couleur(page, libelle, hexa):
    """Couleur précise par « Autres couleurs… » (code HEX), comme un utilisateur ; une seule opération d'historique."""
    palette = ouvrir_palette(page, libelle)
    palette.get_by_role("button", name="Autres couleurs…", exact=True).click()
    champ = palette.locator(".dm-palette__hex")
    champ.fill(hexa)
    champ.press("Enter")
    palette.wait_for(state="detached")


def couleur_predefinie(page, libelle, nom_hexa):
    """Clic sur une pastille de la palette ; nom_hexa = code (#RRGGBB) tel qu'affiché dans son infobulle."""
    palette = ouvrir_palette(page, libelle)
    palette.locator(f".dm-palette__sw[data-color='{nom_hexa.upper()}']").first.click()
    palette.wait_for(state="detached")


def derniere_couleur(page, libelle):
    """Dernière couleur choisie affichée sur le bouton (réappliquée d'un clic sur sa partie principale)."""
    return page.locator(f"{RUBAN} [role=group][aria-label='{libelle}']").get_attribute("data-last-color")
