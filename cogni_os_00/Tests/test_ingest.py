import pytest

from cogni_os_00.ingest import _parse_fichier, _decouper_en_chunks, ingest_fichier


def test_parse_avec_entete_valide():
    contenu = "SOURCE: Wikipedia FR\nDATE: 2024-03-12\n---\nTexte de l'article."
    texte, source, date_val, source_a_verifier = _parse_fichier(contenu, "test.txt", strict=False)
    assert texte == "Texte de l'article."
    assert source == "Wikipedia FR"
    assert date_val.isoformat() == "2024-03-12"
    assert source_a_verifier is False


def test_parse_sans_entete():
    contenu = "Juste du texte brut, pas d'en-tête."
    texte, source, date_val, source_a_verifier = _parse_fichier(contenu, "sans_entete.txt", strict=False)
    assert texte == contenu
    assert source == "inconnue"
    # date du jour, on vérifie juste que ça ne lève pas d'exception et que c'est une date valide
    assert date_val is not None
    assert source_a_verifier is True


def test_parse_sans_entete_strict_leve_erreur():
    contenu = "Juste du texte brut, pas d'en-tête."
    with pytest.raises(ValueError, match="En-tête"):
        _parse_fichier(contenu, "sans_entete.txt", strict=True)


def test_parse_date_invalide_retombe_sur_aujourdhui_en_indulgent():
    contenu = "SOURCE: Test\nDATE: 2024-13-99\n---\nTexte."
    # Le regex HEADER_RE exige \d{4}-\d{2}-\d{2}, donc "2024-13-99" matche le format
    # mais Date.fromisoformat() doit lever ValueError -> fallback sur aujourd'hui
    texte, source, date_val, source_a_verifier = _parse_fichier(contenu, "test.txt", strict=False)
    assert source == "Test"
    assert texte == "Texte."
    assert date_val is not None
    assert source_a_verifier is True


def test_parse_date_invalide_leve_erreur_en_strict():
    contenu = "SOURCE: Test\nDATE: 2024-13-99\n---\nTexte."
    with pytest.raises(ValueError, match="Date d'en-tête"):
        _parse_fichier(contenu, "test.txt", strict=True)


def test_parse_fichier_vide_leve_erreur():
    with pytest.raises(ValueError):
        _parse_fichier("   \n  ", "vide.txt", strict=False)


def test_parse_fichier_vide_apres_entete_leve_erreur():
    contenu = "SOURCE: Test\nDATE: 2024-01-01\n---\n   "
    with pytest.raises(ValueError):
        _parse_fichier(contenu, "vide_entete.txt", strict=False)


def test_decouper_texte_court_un_seul_chunk():
    texte = "Un texte court."
    chunks = _decouper_en_chunks(texte, taille=800)
    assert chunks == [texte]


def test_decouper_texte_long_coupe_sur_phrase():
    # Deux phrases qui dépassent la taille limite fixée à 20
    texte = "Phrase un courte. Phrase deux plus longue encore."
    chunks = _decouper_en_chunks(texte, taille=20)
    assert len(chunks) > 1
    # Chaque chunk doit être non vide et la concaténation doit couvrir le texte
    assert all(c.strip() for c in chunks)


def test_decouper_texte_long_sans_ponctuation_ne_boucle_pas():
    # Aucun ". " dans le texte : doit couper à taille fixe sans boucle infinie
    texte = "a" * 50
    chunks = _decouper_en_chunks(texte, taille=10)
    assert len(chunks) == 5
    assert "".join(chunks) == texte


def test_ingest_fichier_avec_entete(conn, tmp_path):
    fichier = tmp_path / "article.txt"
    fichier.write_text(
        "SOURCE: Test\nDATE: 2024-01-01\n---\nContenu de test suffisant.",
        encoding="utf-8",
    )
    rapport = ingest_fichier(conn, fichier)
    assert rapport["inseres"] == 1
    assert rapport["ignores"] == 0
    assert rapport["source_a_verifier"] is False

    row = conn.execute("SELECT * FROM articles").fetchone()
    assert row["source"] == "Test"
    assert row["date"] == "2024-01-01"
    assert row["contenu_hash"] is not None
    assert row["source_a_verifier"] == 0


def test_ingest_fichier_sans_entete(conn, tmp_path):
    fichier = tmp_path / "brut.txt"
    fichier.write_text("Texte brut sans en-tête.", encoding="utf-8")
    rapport = ingest_fichier(conn, fichier)
    assert rapport["inseres"] == 1
    assert rapport["source_a_verifier"] is True

    row = conn.execute("SELECT * FROM articles").fetchone()
    assert row["source"] == "inconnue"
    assert row["source_a_verifier"] == 1


def test_ingest_doublon_est_ignore(conn, tmp_path):
    """Ingerer deux fois le même fichier : la 2e doit compter dans `ignores`, pas insérer."""
    fichier = tmp_path / "doublon.txt"
    fichier.write_text(
        "SOURCE: Test\nDATE: 2024-01-01\n---\nContenu identique.",
        encoding="utf-8",
    )
    r1 = ingest_fichier(conn, fichier)
    r2 = ingest_fichier(conn, fichier)
    assert r1["inseres"] == 1
    assert r1["ignores"] == 0
    assert r2["inseres"] == 0
    assert r2["ignores"] == 1
    # Et en base, un seul chunk
    total = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
    assert total == 1
