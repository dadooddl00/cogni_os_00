from cogni_os_00.lexique import detecter_sujet, LEXIQUE


def test_match_unique():
    assert detecter_sujet("Le syndrome de sevrage neonatal touche les nouveau-nés.") == "sevrage_neonatal"


def test_aucun_match():
    assert detecter_sujet("Quelle est la capitale du Portugal ?") is None


def test_match_veritas_unique():
    """Le sujet veritas (ajouté lors de l'enrichissement du lexique) doit
    déclencher sur un prompt contenant l'un de ses mots-clés."""
    assert detecter_sujet("Que dit Veritas sur la séparation LLM / règles ?") == "veritas"


def test_match_veritas_insensible_a_la_casse():
    assert detecter_sujet("Le KERNEL VERITAS tranche selon les contraintes") == "veritas"


def test_pas_d_ambiguite_entre_veritas_et_sevrage_neonatal():
    """Un prompt qui mentionne les deux sujets doit retourner None
    (les deux matchent, on refuse l'ambiguïté)."""
    # 'veritas' seul matche veritas, et 'sevrage' matche sevrage_neonatal :
    # les deux sujets se déclenchent -> None.
    resultat = detecter_sujet("Que dit veritas sur le sevrage neonatal ?")
    assert resultat is None


def test_sevrage_neonatal_toujours_detecte_apres_enrichissement():
    """Anti-régression : enrichir le lexique avec veritas ne doit pas casser
    la détection de l'ancien sujet sevrage_neonatal."""
    assert detecter_sujet("Le sevrage neonatal chez le nouveau-né exposé") == "sevrage_neonatal"


def test_chaine_vide():
    assert detecter_sujet("") is None
    assert detecter_sujet(None) is None


def test_insensible_a_la_casse():
    assert detecter_sujet("SEVRAGE NEONATAL chez le nouveau-né") == "sevrage_neonatal"


def test_ambiguite_retourne_none(monkeypatch):
    # On simule un deuxième sujet avec un mot-clé partagé par le même prompt
    lexique_test = dict(LEXIQUE)
    lexique_test["autre_sujet"] = ["subutex"]
    monkeypatch.setattr("cogni_os_00.lexique.LEXIQUE", lexique_test)

    # Ce prompt contient "subutex", qui matche à la fois sevrage_neonatal et autre_sujet
    resultat = detecter_sujet("Traitement au subutex pour le patient.")
    assert resultat is None
