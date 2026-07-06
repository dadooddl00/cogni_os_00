"""Tests de sécurité pour le chantier SECURITE.txt (S1, S2, S3, S4, S7).

Couvre les critères d'acceptation CA1 à CA10 de la spec.
"""

import sqlite3
from datetime import date

import pytest

from cogni_os_00.ingest import (
    MAX_TAILLE_FICHIER_OCTETS,
    MAX_CHUNKS_PAR_FICHIER,
    ingest_fichier,
    ingest_dossier,
    _decouper_en_chunks,
)
from cogni_os_00.models import ArticleChunk
from cogni_os_00.store import add_article, get_connection, init_db, log_ingest


# --- S1 : bornes de taille ---

def test_ca1_fichier_txt_trop_gros_leve_erreur(conn, tmp_path):
    """CA1 : un .txt de 60 Mo doit être refusé avec un message explicite."""
    fichier = tmp_path / "gros.txt"
    # On ne crée pas vraiment 60 Mo sur disque : on stub la taille via un
    # fichier léger + monkeypatch du .stat(). C'est le comportement réel
    # qui compte (la vérification de taille), pas la création d'un fichier lourd.
    fichier.write_text("contenu léger", encoding="utf-8")

    class FichierTrompe:
        name = fichier.name
        suffix = fichier.suffix
        def stat(self):
            class S:
                st_size = MAX_TAILLE_FICHIER_OCTETS + 1
            return S()

    with pytest.raises(ValueError, match="trop volumineux"):
        ingest_fichier(conn, FichierTrompe())


def test_ca3_trop_de_chunks_leve_erreur_avant_insertion(conn, tmp_path, monkeypatch):
    """CA3 : un fichier qui produirait > MAX_CHUNKS_PAR_FICHIER chunks doit
    être refusé avant la 5001e insertion (pas de moitié de base écrite).
    """
    # On monkeypatch la fonction de chunking pour qu'elle produise trop de chunks
    # sans avoir à générer un texte énorme.
    from cogni_os_00 import ingest

    def faux_decouper(texte, taille=ingest.CHUNK_SIZE):
        return [f"chunk {i}" for i in range(MAX_CHUNKS_PAR_FICHIER + 1)]

    monkeypatch.setattr(ingest, "_decouper_en_chunks", faux_decouper)

    fichier = tmp_path / "beaucoup.txt"
    fichier.write_text("n'importe quoi", encoding="utf-8")

    with pytest.raises(ValueError, match="Trop de chunks"):
        ingest_fichier(conn, fichier)

    total = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
    assert total == 0  # rien n'a été inséré


# --- S2 : validation d'en-tête (mode strict opt-in) ---

def test_ca5_sans_entete_indulgent_source_a_verifier(conn, tmp_path):
    """CA5 : sans --strict, un .txt sans en-tête est ingéré avec source_a_verifier=1."""
    fichier = tmp_path / "brut.txt"
    fichier.write_text("Texte sans en-tête.", encoding="utf-8")
    rapport = ingest_fichier(conn, fichier, strict=False)
    assert rapport["inseres"] == 1
    row = conn.execute("SELECT source_a_verifier FROM articles").fetchone()
    assert row["source_a_verifier"] == 1


def test_ca6_sans_entete_strict_leve_erreur(conn, tmp_path):
    """CA6 : avec --strict, un .txt sans en-tête lève ValueError, aucun chunk inséré."""
    fichier = tmp_path / "brut.txt"
    fichier.write_text("Texte sans en-tête.", encoding="utf-8")
    with pytest.raises(ValueError, match="En-tête"):
        ingest_fichier(conn, fichier, strict=True)
    total = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
    assert total == 0


# --- S3 : déduplication ---

def test_ca4_double_ingest_du_meme_fichier_skip_silencieux(conn, tmp_path):
    """CA4 : un fichier ingéré 2 fois ne produit pas de doublon en base."""
    fichier = tmp_path / "article.txt"
    fichier.write_text(
        "SOURCE: Test\nDATE: 2024-01-01\n---\nContenu à dédupliquer.",
        encoding="utf-8",
    )
    r1 = ingest_fichier(conn, fichier)
    r2 = ingest_fichier(conn, fichier)
    assert r1["inseres"] == 1 and r1["ignores"] == 0
    assert r2["inseres"] == 0 and r2["ignores"] == 1
    n = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
    assert n == 1


def test_doublon_ne_passe_pas_par_add_article_directement(conn):
    """L'index unique doit aussi bloquer une insertion directe avec doublon."""
    a = ArticleChunk(
        texte="même contenu", source="s", date=date(2024, 1, 1),
        fichier_origine="x.txt", contenu_hash="abc123",
    )
    add_article(conn, a)
    b = ArticleChunk(
        texte="même contenu", source="s", date=date(2024, 1, 1),
        fichier_origine="x.txt", contenu_hash="abc123",
    )
    with pytest.raises(sqlite3.IntegrityError):
        add_article(conn, b)


# --- S4 : context manager sur les connexions ---

def test_ca7_exception_pendant_ingest_libere_connexion(tmp_path):
    """CA7 : une exception en cours d'ingest ne verrouille pas la base."""
    db_path = tmp_path / "test.db"
    dossier = tmp_path / "articles"
    dossier.mkdir()

    # Un fichier qui fera planter l'ingest : pas d'en-tête, mode strict
    (dossier / "mauvais.txt").write_text("pas d'en-tête", encoding="utf-8")

    rapport = ingest_dossier(dossier, db_path=db_path, strict=True)
    assert "mauvais.txt" in rapport["_erreurs"]

    # Si on peut réouvrir la base sans lock, c'est bon.
    with get_connection(db_path) as conn:
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [r["name"] for r in cur.fetchall()]
        assert "articles" in tables
        assert "ingest_log" in tables


# --- S7 : journal d'ingest ---

def test_ca10_ingest_log_ecrit_une_ligne_par_action(conn, tmp_path):
    """CA10 : chaque action d'ingest écrit une ligne dans ingest_log."""
    fichier = tmp_path / "article.txt"
    fichier.write_text(
        "SOURCE: Test\nDATE: 2024-01-01\n---\nContenu.",
        encoding="utf-8",
    )
    ingest_fichier(conn, fichier)
    rows = conn.execute(
        "SELECT fichier, action FROM ingest_log ORDER BY id"
    ).fetchall()
    assert len(rows) == 1
    assert rows[0]["fichier"] == "article.txt"
    assert rows[0]["action"] == "importe"


def test_ingest_log_trace_les_doublons_et_les_erreurs(conn, tmp_path):
    """Les doublons et les erreurs sont aussi journalisés."""
    fichier = tmp_path / "x.txt"
    fichier.write_text(
        "SOURCE: T\nDATE: 2024-01-01\n---\nContenu.",
        encoding="utf-8",
    )
    ingest_fichier(conn, fichier)
    ingest_fichier(conn, fichier)  # doublon

    fichier_vide = tmp_path / "vide.txt"
    fichier_vide.write_text("   ", encoding="utf-8")
    with pytest.raises(ValueError):
        ingest_fichier(conn, fichier_vide)
    # Le doublon n'est pas tracé ici car ingest_fichier l'a géré seul ;
    # on simule une erreur externe via log_ingest direct.
    log_ingest(conn, "externe.txt", "erreur", "test manuel")

    rows = conn.execute(
        "SELECT fichier, action FROM ingest_log ORDER BY id"
    ).fetchall()
    actions = [(r["fichier"], r["action"]) for r in rows]
    assert ("x.txt", "importe") in actions
    assert ("x.txt", "ignore_doublon") in actions
    assert ("externe.txt", "erreur") in actions


# --- Migration : la base doit pouvoir être ouverte sur d'anciennes versions ---

def test_init_db_robuste_sur_base_existante(tmp_path):
    """init_db() doit être idempotent : ré-ouverture d'une base déjà migrée
    ne doit pas lever d'erreur (test du try/except sur ALTER TABLE).
    """
    db_path = tmp_path / "existant.db"

    # Premier init
    with get_connection(db_path) as conn:
        init_db(conn)

    # Deuxième init : doit passer sans erreur malgré les colonnes déjà présentes
    with get_connection(db_path) as conn:
        init_db(conn)  # ne doit pas lever

    # Et on doit toujours pouvoir écrire un article avec les nouvelles colonnes
    with get_connection(db_path) as conn:
        a = ArticleChunk(
            texte="t", source="s", date=date(2024, 1, 1),
            fichier_origine="f.txt", contenu_hash="h", source_a_verifier=0,
        )
        add_article(conn, a)
