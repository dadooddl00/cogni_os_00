# cogni_os_00/pdf_worker.py
"""
Worker isolé pour extraire du texte d'un PDF.
Usage (appelé via subprocess):
    python -m cogni_os_00.pdf_worker /path/to/file.pdf

Ce module applique des limites via `resource` (Unix) : mémoire virtuelle, temps CPU.
Il renvoie un JSON sur stdout : {"ok": true, "text": "..."} ou {"ok": false, "error": "..."}.
"""

import json
import sys
import os

try:
    import resource
except Exception:
    resource = None

from pypdf import PdfReader


# Limites appliquées au worker (valeurs conservatrices)
MEMORY_LIMIT_BYTES = 200 * 1024 * 1024  # 200 MB
CPU_TIME_SECONDS = 10  # 10 secondes


def _apply_limits():
    if resource is None:
        return
    try:
        # Limite mémoire virtuelle (address space)
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    except Exception:
        pass
    try:
        # Limite temps CPU
        resource.setrlimit(resource.RLIMIT_CPU, (CPU_TIME_SECONDS, CPU_TIME_SECONDS))
    except Exception:
        pass


def _extract_text(path: str) -> str:
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text)
    return "\n".join(pages).strip()


def main():
    if len(sys.argv) != 2:
        print(json.dumps({"ok": False, "error": "usage: pdf_worker <path>"}))
        sys.exit(2)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(json.dumps({"ok": False, "error": "file not found"}))
        sys.exit(3)

    _apply_limits()

    try:
        text = _extract_text(path)
        print(json.dumps({"ok": True, "text": text}))
        sys.exit(0)
    except Exception as e:
        # Ne pas exposer de trace trop verbeuse côté stdout ; on renvoie l'erreur succincte.
        print(json.dumps({"ok": False, "error": str(e)}))
        sys.exit(4)


if __name__ == "__main__":
    main()
