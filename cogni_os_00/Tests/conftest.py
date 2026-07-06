import sys
from pathlib import Path

import pytest

# Permet d'importer cogni_os_00 si les tests sont lancés depuis la racine du projet parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cogni_os_00.store import get_connection, init_db


@pytest.fixture
def conn(tmp_path):
    """Connexion SQLite de test sur une base temporaire, fermée après usage."""
    with get_connection(tmp_path / "test.db") as c:
        init_db(c)
        yield c
