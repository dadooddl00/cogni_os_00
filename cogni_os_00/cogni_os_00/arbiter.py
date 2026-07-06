# cogni_os_00/arbiter.py
"""
Arbitrage entre savoirs contradictoires sur un même sujet.
Règle : confiance d'abord, fraîcheur en départage, jamais de suppression —
un savoir écarté reste consultable, il est juste marqué minoritaire.
"""

from dataclasses import dataclass
from typing import List, Optional

from .models import SavoirActuel

SEUIL_CONTRADICTION_CONFIANCE = 0.15  # écart de confiance en dessous duquel on ne tranche pas


@dataclass
class Verdict:
    sujet: str
    retenu: Optional[SavoirActuel]
    ecartes: List[SavoirActuel]
    tranche: bool  # False si l'écart de confiance est trop faible pour trancher
    raison: str


def detecter_contradiction(savoirs: List[SavoirActuel]) -> bool:
    """Deux savoirs sur le même sujet sont traités comme potentiellement
    contradictoires dès qu'il y en a plus d'un — la vraie détection
    sémantique (texte A nie texte B) sera affinée plus tard avec le LLM ;
    pour l'instant l'arbiter travaille au niveau du sujet, pas du sens.
    """
    return len(savoirs) > 1


def arbitrer(savoirs: List[SavoirActuel]) -> Verdict:
    """Tranche entre plusieurs SavoirActuel du même sujet."""
    if not savoirs:
        return Verdict(sujet="", retenu=None, ecartes=[], tranche=False, raison="aucun savoir disponible")

    sujet = savoirs[0].sujet

    if not detecter_contradiction(savoirs):
        return Verdict(sujet=sujet, retenu=savoirs[0], ecartes=[], tranche=True, raison="savoir unique, pas de contradiction")

    tries = sorted(savoirs, key=lambda s: (s.confiance, s.date), reverse=True)
    meilleur, second = tries[0], tries[1]

    if (meilleur.confiance - second.confiance) < SEUIL_CONTRADICTION_CONFIANCE:
        return Verdict(
            sujet=sujet, retenu=None, ecartes=tries, tranche=False,
            raison=f"écart de confiance trop faible ({meilleur.confiance:.2f} vs {second.confiance:.2f}) — incertitude à signaler telle quelle",
        )

    return Verdict(
        sujet=sujet, retenu=meilleur, ecartes=tries[1:], tranche=True,
        raison=f"confiance la plus élevée ({meilleur.confiance:.2f}, source: {meilleur.source})",
    )
