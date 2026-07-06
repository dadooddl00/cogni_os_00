from datetime import date

from cogni_os_00.memory import (
    init_memory_db,
    log_observation,
    get_observations,
    export_txt,
    importer_txt_existant,
)


def test_log_et_get_observation(conn):
    init_memory_db(conn)
    log_observation(conn, "Première observation.", tag="cogni_os_00")

    obs = get_observations(conn)
    assert len(obs) == 1
    assert obs[0].texte == "Première observation."
    assert obs[0].tag == "cogni_os_00"
    assert obs[0].date == date.today()


def test_log_observation_date_explicite(conn):
    init_memory_db(conn)
    log_observation(conn, "Observation datée.", date=date(2024, 1, 1))

    obs = get_observations(conn)
    assert obs[0].date == date(2024, 1, 1)


def test_get_observations_vide(conn):
    init_memory_db(conn)
    assert get_observations(conn) == []


def test_filtre_par_tag(conn):
    init_memory_db(conn)
    log_observation(conn, "A", tag="veritas")
    log_observation(conn, "B", tag="cogni_os_00")

    obs = get_observations(conn, tag="veritas")
    assert len(obs) == 1
    assert obs[0].texte == "A"


def test_filtre_par_date_depuis(conn):
    init_memory_db(conn)
    log_observation(conn, "ancienne", date=date(2024, 1, 1))
    log_observation(conn, "récente", date=date(2024, 6, 1))

    obs = get_observations(conn, depuis=date(2024, 3, 1))
    assert len(obs) == 1
    assert obs[0].texte == "récente"


def test_ordre_chronologique(conn):
    init_memory_db(conn)
    log_observation(conn, "deuxième", date=date(2024, 2, 1))
    log_observation(conn, "premier", date=date(2024, 1, 1))

    obs = get_observations(conn)
    assert [o.texte for o in obs] == ["premier", "deuxième"]


def test_export_txt(conn, tmp_path):
    init_memory_db(conn)
    log_observation(conn, "contenu à exporter", tag="cogni_os_00", date=date(2024, 1, 1))

    chemin = export_txt(conn, tmp_path / "export.txt")
    contenu = chemin.read_text(encoding="utf-8")
    assert "[2024-01-01]" in contenu
    assert "(cogni_os_00)" in contenu
    assert "contenu à exporter" in contenu


def test_export_txt_filtre_par_tag(conn, tmp_path):
    init_memory_db(conn)
    log_observation(conn, "A", tag="veritas", date=date(2024, 1, 1))
    log_observation(conn, "B", tag="cogni_os_00", date=date(2024, 1, 2))

    chemin = export_txt(conn, tmp_path / "export.txt", tag="veritas")
    contenu = chemin.read_text(encoding="utf-8")
    assert "A" in contenu
    assert "B" not in contenu


def test_importer_txt_existant(conn, tmp_path):
    init_memory_db(conn)
    fichier = tmp_path / "ancien_log.txt"
    fichier.write_text("Contenu d'un ancien journal manuel.", encoding="utf-8")

    id_insere = importer_txt_existant(conn, fichier)

    obs = get_observations(conn)
    assert len(obs) == 1
    assert obs[0].id == id_insere
    assert obs[0].texte == "Contenu d'un ancien journal manuel."
    assert obs[0].tag == f"import:{fichier.name}"
    assert obs[0].date == date.today()


def test_importer_txt_existant_tag_explicite(conn, tmp_path):
    init_memory_db(conn)
    fichier = tmp_path / "ancien_log.txt"
    fichier.write_text("Contenu.", encoding="utf-8")

    importer_txt_existant(conn, fichier, tag="manuel")

    obs = get_observations(conn)
    assert obs[0].tag == "manuel"
