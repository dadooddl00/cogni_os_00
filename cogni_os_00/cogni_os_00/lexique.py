# cogni_os_00/lexique.py
"""
Extraction de sujet par lexique mot-clé -> sujet.

Intermédiaire volontairement simple entre "aucune extraction" et "LLM complet" :
un dict statique, une correspondance par sous-chaîne insensible à la casse.
Pas de scoring, pas de désambiguïsation sémantique — si plusieurs sujets
matchent, on refuse de trancher (None) plutôt que de deviner.

Objectif : débloquer l'arbitrage dans interface.consulter() pour les cas
courants, sans dupliquer le rôle d'un futur module NLP/LLM (Veritas ou
une itération future de COGNI-OS_00 lui-même).

Ce fichier est fait pour être édité à la main au fil de l'usage : chaque
nouveau sujet arbitré dans la base mérite ses mots-clés ici.
"""

from typing import Dict, List, Optional

# sujet -> liste de mots-clés (sous-chaînes) qui le déclenchent.
# Garder les mots-clés spécifiques : un mot-clé trop générique ("bébé",
# "traitement") produira des faux positifs sur d'autres sujets futurs.
LEXIQUE: Dict[str, List[str]] = {
    "sevrage_neonatal": [
        "sevrage neonatal",
        "sevrage néonatal",
        "syndrome de sevrage",
        "nouveau-ne expose",
        "nouveau-né exposé",
        "subutex",
        "methadone nouveau-ne",
        "méthadone nouveau-né",
    ],
    "veritas": [
        "veritas",
        "kernel veritas",
        "protocole veritas",
        "veritas framework",
        "veritas nemesis",
    ],
}


def detecter_sujet(prompt: str) -> Optional[str]:
    """Retourne le sujet détecté dans `prompt`, ou None si aucun match
    ou si plusieurs sujets différents matchent (ambiguïté -> on ne tranche pas).
    """
    if not prompt:
        return None

    prompt_normalise = prompt.lower()
    sujets_matches = set()

    for sujet, mots_cles in LEXIQUE.items():
        for mot_cle in mots_cles:
            if mot_cle.lower() in prompt_normalise:
                sujets_matches.add(sujet)
                break

    if len(sujets_matches) == 1:
        return sujets_matches.pop()
    return None  # aucun match, ou ambiguïté entre plusieurs sujets
