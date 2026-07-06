# cogni_os_00/memory.py
"""
Journal brut des observations de session.

Volontairement séparé de SavoirActuel : une observation de session n'est pas
une affirmation arbitrable (pas de confiance, pas de sujet, pas de logique
de contradiction). C'est une trace chronologique — ce qui s'est passé,
ce qui a été décidé, ce qui reste à faire — utile pour reconstituer le
contexte d'une session future, rien de plus.

Table dédiée dans la même base SQLite que le reste de COGNI-OS_00,
pour éviter de gérer un second fichier, mais sans aucun lien avec
savoirs_actuels ni articles.
"""

import sqlite3
from dataclasses import dataclass
from datetime import date as Date, datetime
from pathlib import Path
from typing import List, Optional

from .store import get_connection, DB_PATH


@dataclass
class Observation:
    """Une entrée de journal de session. Pas de confiance, pas d'arbitrage."""
    texte: str
    date: Date
    tag: Optional[str] = None  # libre, ex: "veritas", "cogni_os_00", "decision"
    id: Optional[int] = None


def init_memory_db(conn: sqlite3.Connection) -> None:
    """Crée la table si elle n'existe pas. Indépendant de init_db(store.py)."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS observations_session (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texte TEXT NOT NULL,
            date TEXT NOT NULL,
            tag TEXT
        )
    """)
    conn.commit()


def log_observation(conn: sqlite3.Connection, texte: str, tag: Optional[str] = None,
                     date: Optional[Date] = None) -> int:
    """Ajoute une observation. Date du jour par défaut."""
    date = date or Date.today()
    cur = conn.execute(
        "INSERT INTO observations_session (texte, date, tag) VALUES (?, ?, ?)",
        (texte, date.isoformat(), tag),
    )
    conn.commit()
    return cur.lastrowid


def get_observations(conn: sqlite3.Connection, tag: Optional[str] = None,
                      depuis: Optional[Date] = None) -> List[Observation]:
    """Relit le journal, filtrable par tag et/ou date de début. Ordre chronologique."""
    query = "SELECT * FROM observations_session WHERE 1=1"
    params = []
    if tag:
        query += " AND tag = ?"
        params.append(tag)
    if depuis:
        query += " AND date >= ?"
        params.append(depuis.isoformat())
    query += " ORDER BY date ASC, id ASC"

    rows = conn.execute(query, params).fetchall()
    return [
        Observation(id=r["id"], texte=r["texte"], date=Date.fromisoformat(r["date"]), tag=r["tag"])
        for r in rows
    ]


def export_txt(conn: sqlite3.Connection, chemin: Path, tag: Optional[str] = None) -> Path:
    """Exporte le journal en .txt lisible, pour transition douce depuis le logging manuel."""
    obs = get_observations(conn, tag=tag)
    lignes = [f"[{o.date.isoformat()}]" + (f" ({o.tag})" if o.tag else "") + f" {o.texte}" for o in obs]
    chemin.write_text("\n".join(lignes), encoding="utf-8")
    return chemin


def importer_txt_existant(conn: sqlite3.Connection, chemin: Path, tag: Optional[str] = None) -> int:
    """Importe un ancien fichier .txt de logging manuel en une seule observation
    horodatée à aujourd'hui (pas de parsing ligne par ligne : le contenu manuel
    n'a pas de format garanti). Retourne l'id inséré.
    """
    texte = chemin.read_text(encoding="utf-8").strip()
    return log_observation(conn, texte=texte, tag=tag or f"import:{chemin.name}")


if __name__ == "__main__":
    with get_connection(DB_PATH) as conn:
        init_memory_db(conn)
        log_observation(conn, "memory.py créé et testé.", tag="cogni_os_00")
        for o in get_observations(conn):
            print(o)
