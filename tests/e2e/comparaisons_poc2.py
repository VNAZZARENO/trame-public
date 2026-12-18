"""Comparaisons des scripts e2e adaptées au schéma poc-2 (contrat commun v1.2, § 4 et § 10).

En poc-2, une zone de texte porte content.paragraphs en plus de content.text (sa projection). Les scripts écrits en poc-1
ne neutralisaient que content.text : ces fonctions calculent les paragraphes ATTENDUS, au lieu de les ignorer, pour que
toute modification non voulue (autre passage, style, niveau, liste, autre élément) reste détectée.
Testées par mutation dans test_comparaisons_poc2.py.
"""
import copy

LF, CR = chr(10), chr(13)


def paragraphes_depuis_texte(texte):
    """Migration M3 du contrat : une ligne = un paragraphe d'un passage sans style, niveau 0, sans liste."""
    texte = texte.replace(CR + LF, LF).replace(CR, LF)
    return [{'runs': [{'text': ligne, 'style': {}}], 'level': 0, 'list': None} for ligne in texte.split(LF)]


def projection(paragraphes):
    return LF.join(''.join(r['text'] for r in p['runs']) for p in paragraphes)


def remplacer_premier(paragraphes, ancien, nouveau):
    """Paragraphes attendus quand la 1re occurrence de `ancien` (dans un passage) devient `nouveau` : rien d'autre ne change."""
    resultat = copy.deepcopy(paragraphes)
    for p in resultat:
        for r in p['runs']:
            if ancien in r['text']:
                r['text'] = r['text'].replace(ancien, nouveau, 1)
                return resultat
    raise ValueError(f'« {ancien} » absent des passages')


def migrer_elements(projet_poc1):
    """Projet poc-1 → éléments tels que le serveur poc-2 les renvoie (seuls les textes reçoivent leurs paragraphes)."""
    elements = {}
    for s in projet_poc1['slides']:
        for e in s['elements']:
            e = copy.deepcopy(e)
            if e['kind'] == 'text' and 'paragraphs' not in e['content']:
                e['content']['paragraphs'] = paragraphes_depuis_texte(e['content']['text'])
                e['content']['text'] = projection(e['content']['paragraphs'])
            elements[e['elementId']] = e
    return elements


def elements_differents(reference, enregistres, ignorer=()):
    """Identifiants des éléments de `reference` absents ou différents dans `enregistres` (hors `ignorer`)."""
    return [k for k, e in reference.items() if k not in ignorer and enregistres.get(k) != e]
