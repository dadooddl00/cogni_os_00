# tests/test_ingest_security.py
import subprocess
import sqlite3
from pathlib import Path
import json
import pytest

from cogni_os_00.ingest import ingest_fichier
from cogni_os_00.store import get_connection, init_db

def test_reject_binary_txt(tmp_path):
    db_path = tmp_path / "test.db"
    file_path = tmp_path / "bad.txt"
    file_path.write_bytes(b"\x00\x01\x02\x03")

    with get_connection(db_path) as conn:
        init_db(conn)
        with pytest.raises(ValueError):
            ingest_fichier(conn, file_path)

def test_pdf_worker_timeout(monkeypatch, tmp_path):
    # crée un fichier avec header PDF
    db_path = tmp_path / "test.db"
    pdf_path = tmp_path / "doc.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%EOF\n")

    # forcer subprocess.run à lever TimeoutExpired
    def fake_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=kwargs.get('timeout', 1))

    monkeypatch.setattr('subprocess.run', fake_run)

    with get_connection(db_path) as conn:
        init_db(conn)
        with pytest.raises(ValueError):
            ingest_fichier(conn, pdf_path)
