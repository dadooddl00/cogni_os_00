# cogni_os_00/models.py
"""
Dataclasses du système COGNI-OS_00.
"""

from dataclasses import dataclass
from datetime import date as Date
from typing import Optional


@dataclass
class SavoirActuel:
    """Une affirmation horodatée, sourcée, avec un score de confiance modulable.

    Remplace le terme anglais 'claim' : ce n'est pas une vérité figée,
    c'est l'état du savoir tel qu'on le connaît à un instant donné,
    révisable si une information plus fiable ou plus récente apparaît.
    """
    texte: str
    source: str
    date: Date
    confiance: float  # 0.0 à 1.0
    sujet: str  # clé de regroupement pour détecter les contradictions (ex: "sevrage_neonatal")
    id: Optional[int] = None

    def __post_init__(self):
        self.confiance = max(0.0, min(1.0, self.confiance))


@dataclass
class ArticleChunk:
    """Fragment de texte encyclopédique importé depuis un fichier local.

    `contenu_hash` est l'empreinte SHA-256 du texte normalisé (strip + NFC).
    Calculée à l'ingest, sert à la déduplication (idx_articles_doublon).
    `source_a_verifier` vaut 1 pour les chunks ingérés sans en-tête
    SOURCE/DATE valide, 0 sinon — permet un filtrage ultérieur sans
    casser la rétrocompatibilité des imports indulgents.
    """
    texte: str
    source: str
    date: Date
    fichier_origine: str
    contenu_hash: Optional[str] = None
    source_a_verifier: int = 0
    id: Optional[int] = None
    score: Optional[float] = None  # score BM25 brut (FTS5), non persisté en base
