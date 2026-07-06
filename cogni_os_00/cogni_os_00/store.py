# cogni_os_00/store.py
"""
Base locale SQLite : savoirs_actuels (affirmations) + articles (encyclopédie).
Aucun accès réseau ici — tout est lu/écrit en local.
"""

import re
import sqlite3
from contextlib import contextmanager
from datetime import date as Date
from pathlib import Path
from typing import Iterator, List, Optional

import os
import stat

from .models import SavoirActuel, ArticleChunk

DB_PATH = Path(__file__).parent / "cogni_os_00.db"


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    """Ouvre une connexion SQLite et la ferme même en cas d'exception.

    Durcissements :
    - timeout de connexion raisonnable,
    - PRAGMA journal_mode=WAL pour meilleures performances concurrentes,
    - PRAGMA busy_timeout pour réduire les erreurs 'database is locked',
    - permissions du fichier .db limitées à 0o600 quand possible.
    """
    # si le fichier existe déjà, s'assurer des permissions minimales
    try:
        if db_path.exists():
            # restreindre les permissions à owner rw uniquement
            os.chmod(str(db_path), 0o600)
    except Exception:
        # ne pas échouer l'ouverture de la DB pour une chmod qui échoue (ex: Windows)
        pass

    # connexion avec timeout pour les verrous
    conn = sqlite3.connect(str(db_path), timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        # PRAGMA durcissements
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")  # 5000 ms
        except Exception:
            # tolérer les bases plus anciennes ou systèmes sans WAL
            pass

        yield conn
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    """Crée les tables si elles n'existent pas."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS savoirs_actuels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texte TEXT NOT NULL,
            source TEXT NOT NULL,
            date TEXT NOT NULL,
            confiance REAL NOT NULL,
            sujet TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texte TEXT NOT NULL,
            source TEXT NOT NULL,
            date TEXT NOT NULL,
            fichier_origine TEXT NOT NULL
        )
    """)
    # Migration : ajout des colonnes introduites après la création initiale.
    # SQLite ne supportant pas ADD COLUMN IF NOT EXISTS, on encaisse l'erreur
    # "duplicate column name" sur les bases existantes. C'est intentionnel :
    # une migration dédiée serait surdimensionnée pour deux colonnes.
    for colonne, définition in (
        ("contenu_hash", "TEXT"),
        ("source_a_verifier", "INTEGER DEFAULT 0"),
    ):
        try:
            conn.execute(f"ALTER TABLE articles ADD COLUMN {colonne} {définition}")
        except sqlite3.OperationalError:
            pass  # la colonne existe déjà, on ne fait rien
    # Index unique : empêche la réinsertion d'un chunk déjà connu
    # pour un même fichier. La déduplication est par (fichier, hash).
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_articles_doublon
        ON articles(fichier_origine, contenu_hash)
        WHERE contenu_hash IS NOT NULL
    """)
    # Recherche plein texte sur les articles
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
            texte, source, fichier_origine, content='articles', content_rowid='id'
        )
    """)
    # Synchronisation FTS <-> table articles
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS articles_ai AFTER INSERT ON articles BEGIN
            INSERT INTO articles_fts(rowid, texte, source, fichier_origine)
            VALUES (new.id, new.texte, new.source, new.fichier_origine);
        END
    """)
    # Journal d'ingest : trace chaque action pour audit. Pas de dépendance
    # externe, on reste cohérent avec l'architecture "tout en SQLite".
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ingest_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            fichier TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT
        )
    """)
    conn.commit()


def add_savoir(conn: sqlite3.Connection, savoir: SavoirActuel) -> int:
    cur = conn.execute(
        "INSERT INTO savoirs_actuels (texte, source, date, confiance, sujet) VALUES (?, ?, ?, ?, ?)",
        (savoir.texte, savoir.source, savoir.date.isoformat(), savoir.confiance, savoir.sujet),
    )
    conn.commit()
    return cur.lastrowid


def add_article(conn: sqlite3.Connection, article: ArticleChunk) -> int:
    """Insère un chunk. Lève sqlite3.IntegrityError si (fichier, hash)
    existe déjà — l'appelant (ingest.py) intercepte pour dédupliquer.
    """
    cur = conn.execute(
        """INSERT INTO articles
           (texte, source, date, fichier_origine, contenu_hash, source_a_verifier)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            article.texte, article.source, article.date.isoformat(),
            article.fichier_origine, article.contenu_hash, article.source_a_verifier,
        ),
    )
    conn.commit()
    return cur.lastrowid


def log_ingest(conn: sqlite3.Connection, fichier: str, action: str, details: Optional[str] = None) -> int:
    """Écrit une ligne dans ingest_log. Actions normalisées :
    'importe' / 'ignore_doublon' / 'refuse_taille' / 'refuse_entete' / 'erreur'.
    """
    cur = conn.execute(
        "INSERT INTO ingest_log (date, fichier, action, details) VALUES (?, ?, ?, ?)",
        (Date.today().isoformat(), fichier, action, details),
    )
    conn.commit()
    return cur.lastrowid


def get_savoirs_par_sujet(conn: sqlite3.Connection, sujet: str) -> List[SavoirActuel]:
    rows = conn.execute(
        "SELECT * FROM savoirs_actuels WHERE sujet = ? ORDER BY date DESC", (sujet,)
    ).fetchall()
    return [
        SavoirActuel(
            id=r["id"], texte=r["texte"], source=r["source"],
            date=Date.fromisoformat(r["date"]), confiance=r["confiance"], sujet=r["sujet"],
        )
        for r in rows
    ]


def _nettoyer_requete_fts(query: str) -> str:
    """Transforme une phrase libre en requête FTS5 sûre.

    FTS5 interprète les tirets, deux-points, guillemets et opérateurs
    (AND/OR/NOT/NEAR) comme de la syntaxe de requête, pas comme du texte.
    Une question brute ("Que sait-on du sevrage neonatal ?") fait donc
    planter MATCH (ex: "sait-on" -> colonne "on" inconnue). On extrait ici
    les mots (accents inclus) et on les rejoint avec OR, chacun entre
    guillemets doubles pour neutraliser tout caractère spécial restant.
    """
    mots = re.findall(r"[^\W\d_]+", query, flags=re.UNICODE)
    if not mots:
        return '""'
    return " OR ".join(f'"{m}"' for m in mots)


def search_articles(conn: sqlite3.Connection, query: str, limit: int = 5) -> List[ArticleChunk]:
    """Recherche plein texte dans les articles importés, triée par pertinence BM25.

    bm25(articles_fts) est négatif-croissant : un score plus bas signifie
    une meilleure pertinence. D'où le tri ASC plutôt que DESC.
    """
    requete_fts = _nettoyer_requete_fts(query)
    rows = conn.execute(
        """
        SELECT articles.id, articles.texte, articles.source, articles.date,
               articles.fichier_origine, articles.contenu_hash,
               articles.source_a_verifier,
               bm25(articles_fts) AS score
        FROM articles_fts
        JOIN articles ON articles.id = articles_fts.rowid
        WHERE articles_fts MATCH ?
        ORDER BY bm25(articles_fts) ASC
        LIMIT ?
        """,
        (requete_fts, limit),
    ).fetchall()
    return [
        ArticleChunk(
            id=r["id"], texte=r["texte"], source=r["source"],
            date=Date.fromisoformat(r["date"]), fichier_origine=r["fichier_origine"],
            contenu_hash=r["contenu_hash"], source_a_verifier=r["source_a_verifier"] or 0,
            score=r["score"],
        )
        for r in rows
    ]



