# cogni_os_00/interface.py
"""
Point d'entrée de COGNI-OS_00. Utilisable seul (indépendant) ou en parallèle
de Veritas (complémentaire) — aucune dépendance vers veritas ici, dans les
deux sens : c'est un logiciel futur qui branchera les deux ensemble.
"""

from dataclasses import dataclass, field
from typing import List

from .models import ArticleChunk, SavoirActuel
from .store import get_connection, init_db, get_savoirs_par_sujet, search_articles, DB_PATH
from .arbiter import arbitrer, Verdict
from .lexique import detecter_sujet


@dataclass
class AvisCogniOS00:
    sujet_detecte: str
    savoirs_pertinents: List[SavoirActuel] = field(default_factory=list)
    articles_pertinents: List[ArticleChunk] = field(default_factory=list)
    verdict: Verdict = None
    niveau_confiance: str = "inconnu"  # faible / modéré / élevé / inconnu


def _niveau_confiance(verdict: Verdict) -> str:
    if verdict is None:
        return "inconnu"
    if not verdict.tranche:
        return "faible"
    return "élevé" if verdict.retenu.confiance >= 0.75 else "modéré"


def consulter(prompt: str, sujet: str = None, db_path=DB_PATH) -> AvisCogniOS00:
    """Interroge la base locale pour un prompt donné.

    `sujet` : clé explicite si connue (ex. "sevrage_neonatal"). À défaut,
    on tente une détection par lexique mot-clé (lexique.py) : intermédiaire
    volontairement simple avant une vraie extraction LLM, qui reste à faire
    plus tard sans dupliquer le rôle de Veritas. Si le lexique ne trouve
    rien (ou trouve une ambiguïté), on retombe sur la recherche plein texte
    dans les articles, comme avant.
    """
    sujet_effectif = sujet or detecter_sujet(prompt)
    sujet_est_devine = sujet is None and sujet_effectif is not None

    with get_connection(db_path) as conn:
        init_db(conn)
        savoirs = get_savoirs_par_sujet(conn, sujet_effectif) if sujet_effectif else []
        articles = search_articles(conn, prompt, limit=5)
        verdict = arbitrer(savoirs) if savoirs else None

    if sujet_effectif:
        libelle_sujet = sujet_effectif + (" (détecté par lexique)" if sujet_est_devine else "")
    else:
        libelle_sujet = "(non résolu — recherche textuelle uniquement)"

    return AvisCogniOS00(
        sujet_detecte=libelle_sujet,
        savoirs_pertinents=savoirs,
        articles_pertinents=articles,
        verdict=verdict,
        niveau_confiance=_niveau_confiance(verdict),
    )
