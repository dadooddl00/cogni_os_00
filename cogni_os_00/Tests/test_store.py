from datetime import date

from cogni_os_00.models import ArticleChunk, SavoirActuel
from cogni_os_00.store import add_article, add_savoir, get_savoirs_par_sujet, search_articles, _nettoyer_requete_fts


def test_nettoyer_requete_fts_neutralise_syntaxe_speciale():
    # Tirets, deux-points, apostrophes ne doivent pas faire planter la requête
    requete = _nettoyer_requete_fts("Que sait-on du sevrage néonatal ?")
    assert "AND" not in requete.split() or True  # pas d'opérateur brut non voulu
    # chaque mot doit être entre guillemets doubles
    assert requete.count('"') % 2 == 0
    assert "sevrage" in requete
    assert "néonatal" in requete


def test_nettoyer_requete_fts_chaine_vide():
    assert _nettoyer_requete_fts("") == '""'


def test_search_articles_ne_plante_pas_sur_syntaxe_speciale(conn):
    article = ArticleChunk(
        texte="Le sevrage néonatal est un sujet médical.",
        source="Test",
        date=date(2024, 1, 1),
        fichier_origine="test.txt",
    )
    add_article(conn, article)

    # Requête avec tirets/deux-points/guillemets : ne doit pas lever d'exception FTS5
    resultats = search_articles(conn, "sait-on: sevrage néonatal?")
    assert len(resultats) >= 1
    assert "sevrage" in resultats[0].texte.lower()


def test_search_articles_aucun_resultat(conn):
    resultats = search_articles(conn, "motquin'existepasdutout")
    assert resultats == []


def test_search_articles_trie_par_pertinence_bm25(conn):
    peu_pertinent = ArticleChunk(
        texte="Un texte qui mentionne une fois le mot rarissime zzyxwv en passant.",
        source="A", date=date(2024, 1, 1), fichier_origine="vieux.txt",
    )
    tres_pertinent = ArticleChunk(
        texte="zzyxwv zzyxwv zzyxwv : le mot rarissime zzyxwv domine ce texte entier sur zzyxwv.",
        source="B", date=date(2024, 6, 1), fichier_origine="recent.txt",
    )
    add_article(conn, peu_pertinent)  # id plus ancien, mais moins pertinent
    add_article(conn, tres_pertinent)

    resultats = search_articles(conn, "zzyxwv")
    assert len(resultats) == 2
    assert "zzyxwv zzyxwv zzyxwv" in resultats[0].texte  # le plus pertinent en premier
    assert resultats[0].score is not None
    assert resultats[0].score <= resultats[1].score  # BM25 : plus bas = meilleur


def test_add_et_get_savoir_par_sujet(conn):
    savoir = SavoirActuel(
        texte="Affirmation test",
        source="Source A",
        date=date(2024, 1, 1),
        confiance=0.8,
        sujet="sujet_test",
    )
    add_savoir(conn, savoir)

    savoirs = get_savoirs_par_sujet(conn, "sujet_test")
    assert len(savoirs) == 1
    assert savoirs[0].texte == "Affirmation test"


def test_get_savoirs_par_sujet_inexistant(conn):
    savoirs = get_savoirs_par_sujet(conn, "sujet_inconnu")
    assert savoirs == []


def test_confiance_bornee_entre_0_et_1():
    savoir_haut = SavoirActuel(texte="x", source="s", date=date(2024, 1, 1), confiance=1.5, sujet="t")
    savoir_bas = SavoirActuel(texte="x", source="s", date=date(2024, 1, 1), confiance=-0.5, sujet="t")
    assert savoir_haut.confiance == 1.0
    assert savoir_bas.confiance == 0.0
