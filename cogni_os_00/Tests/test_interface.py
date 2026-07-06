from datetime import date

from cogni_os_00.models import SavoirActuel
from cogni_os_00.store import add_savoir
from cogni_os_00.interface import consulter


def test_consulter_sujet_explicite(tmp_path):
    db_path = tmp_path / "test.db"
    from cogni_os_00.store import get_connection, init_db
    with get_connection(db_path) as conn:
        init_db(conn)
        savoir = SavoirActuel(texte="fait test", source="src", date=date(2024, 1, 1), confiance=0.8, sujet="mon_sujet")
        add_savoir(conn, savoir)

    avis = consulter("question sans rapport avec le lexique", sujet="mon_sujet", db_path=db_path)
    assert avis.sujet_detecte == "mon_sujet"
    assert len(avis.savoirs_pertinents) == 1
    assert avis.niveau_confiance == "élevé"  # confiance 0.8 >= seuil 0.75


def test_consulter_sujet_detecte_par_lexique(tmp_path):
    db_path = tmp_path / "test.db"
    avis = consulter("Le sevrage neonatal est fréquent chez les nouveau-nés exposés.", db_path=db_path)
    assert "sevrage_neonatal" in avis.sujet_detecte
    assert "détecté par lexique" in avis.sujet_detecte


def test_consulter_aucun_sujet_resolu(tmp_path):
    db_path = tmp_path / "test.db"
    avis = consulter("Quelle est la capitale du Portugal ?", db_path=db_path)
    assert avis.sujet_detecte == "(non résolu — recherche textuelle uniquement)"
    assert avis.verdict is None
    assert avis.niveau_confiance == "inconnu"


def test_consulter_veritas_avec_arbitrage_reel(tmp_path):
    """Test d'intégration : un sujet détecté par le lexique ET des savoirs
    en base déclenchent un vrai arbitrage. Le verdict retenu doit être
    celui à la confiance la plus élevée, et les savoirs plus faibles
    doivent rester consultables dans `savoirs_pertinents` (jamais
    supprimés)."""
    db_path = tmp_path / "test.db"
    from cogni_os_00.store import get_connection, init_db
    with get_connection(db_path) as conn:
        init_db(conn)
        # 3 savoirs veritas : un fort, deux plus faibles
        add_savoir(conn, SavoirActuel(
            texte="Reality is the final arbiter.",
            source="Veritas Nemesis 1.0", date=date(2026, 7, 1),
            confiance=0.85, sujet="veritas",
        ))
        add_savoir(conn, SavoirActuel(
            texte="Veritas applique a veritas une boucle d'auto-critique.",
            source="Audit Veritas", date=date(2026, 7, 3),
            confiance=0.62, sujet="veritas",
        ))
        add_savoir(conn, SavoirActuel(
            texte="Toute connaissance est provisoire.",
            source="Preambule Veritas", date=date(2026, 7, 1),
            confiance=0.60, sujet="veritas",
        ))

    avis = consulter("Que dit Veritas sur l'auto-critique ?", db_path=db_path)
    # Sujet bien détecté par le nouveau lexique
    assert "veritas" in avis.sujet_detecte
    # Les 3 savoirs sont remontés (pas de filtrage destructeur)
    assert len(avis.savoirs_pertinents) == 3
    # L'arbitre a tranché sur le plus confiant
    assert avis.verdict is not None
    assert avis.verdict.tranche is True
    assert avis.verdict.retenu is not None
    assert avis.verdict.retenu.confiance == 0.85
    # Les 2 autres restent consultables dans les écartés
    assert len(avis.verdict.ecartes) == 2
    # Niveau de confiance global = élevé (0.85 >= 0.75)
    assert avis.niveau_confiance == "élevé"
