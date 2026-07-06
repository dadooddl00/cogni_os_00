# cogni_os_00/ingest.py
"""
Import des articles locaux (fichiers .txt et .pdf) dans la base SQLite.

Format attendu d'un fichier .txt :
    SOURCE: <nom de la source>
    DATE: <YYYY-MM-DD>
    ---
    <texte de l'article>

Si l'en-tête est absent :
- en mode par défaut (strict=False) : source="inconnue" et date=aujourd'hui,
  un avertissement est logué et le champ source_a_verifier=1 est posé
  sur les chunks pour permettre un filtrage ultérieur ;
- en mode strict (strict=True) : ValueError, fichier refusé.

Pour les fichiers .pdf, le texte est extrait via un worker subprocess isolé
(voir cogni_os_00.pdf_worker) ; un PDF n'ayant pas le format d'en-tête
SOURCE/DATE des .txt, source="inconnue" et date=Date.today() sont always utilisés.

Sécurité (chantier SECURITE.txt, S1/S2/S3) :
- borne de taille par fichier (MAX_TAILLE_FICHIER_OCTETS) ;
- borne de chunks par fichier (MAX_CHUNKS_PAR_FICHIER) ;
- déduplication par empreinte SHA-256 sur (fichier_origine, contenu_hash) ;
- refus d'un fichier qui ré-intégrerait un contenu déjà connu.
"""

import hashlib
import re
import sqlite3
import unicodedata
from datetime import date as Date
from pathlib import Path
from typing import List, Tuple

# subprocess pour appeler le worker isolé
import subprocess
import json
import sys

from pypdf import PdfReader  # conservé pour compatibilité minimale (non utilisé dans worker)

from .models import ArticleChunk
from .store import add_article, get_connection, init_db, log_ingest, DB_PATH

HEADER_RE = re.compile(
    r"^SOURCE:\s*(?P<source>.+)\nDATE:\s*(?P<date>\d{4}-\d{2}-\d{2})\n---\n",
    re.MULTILINE,
)

CHUNK_SIZE = 800  # caractères par chunk, pour permettre une recherche FTS pertinente

# S1 : bornes de sécurité. 50 Mo / fichier, 5000 chunks / fichier.
# Au-delà, pypdf montre des instabilités et un .txt de 50 Mo est déjà
# largement au-dessus de ce qu'on manipule en pratique.
MAX_TAILLE_FICHIER_OCTETS = 50_000_000
MAX_CHUNKS_PAR_FICHIER = 5000


def _normaliser_texte(texte: str) -> str:
    """Normalise pour le calcul d'empreinte : strip + NFC unicode.
    Garantit que deux fichiers identiques au caractère près produisent
    le même hash, indépendamment des variations d'encodage.
    """
    return unicodedata.normalize("NFC", texte.strip())


def _calculer_hash(texte: str) -> str:
    return hashlib.sha256(_normaliser_texte(texte).encode("utf-8")).hexdigest()


def _parse_fichier(contenu: str, nom_fichier: str, strict: bool) -> Tuple[str, str, Date, bool]:
    """Extrait (texte, source, date, source_a_verifier) d'un fichier .txt.

    `source_a_verifier` vaut True si le fichier a été ingéré sans en-tête
    valide (mode indulgent), False sinon. En mode strict, une exception
    est levée dans ce cas.
    """
    match = HEADER_RE.match(contenu)
    if match:
        source = match.group("source").strip()
        date_str = match.group("date").strip()
        texte = contenu[match.end():].strip()
        try:
            date_val = Date.fromisoformat(date_str)
            source_a_verifier = False
        except ValueError:
            if strict:
                raise ValueError(
                    f"Date d'en-tête invalide pour {nom_fichier} : {date_str!r}"
                )
            # en-tête partiellement valide : on garde la source, on signale
            # via source_a_verifier, et la date retombe sur aujourd'hui.
            date_val = Date.today()
            source_a_verifier = True
    else:
        if strict:
            raise ValueError(
                f"En-tête SOURCE/DATE absent pour {nom_fichier} (mode strict)"
            )
        print(f"[AVERTISSEMENT] pas d'en-tête SOURCE/DATE pour {nom_fichier}, "
              f"valeurs par défaut utilisées (source='inconnue', date=aujourd'hui)")
        source, date_val = "inconnue", Date.today()
        texte = contenu.strip()
        source_a_verifier = True

    if not texte:
        raise ValueError(f"Fichier vide ou illisible : {nom_fichier}")

    return texte, source, date_val, source_a_verifier


def _extraire_texte_pdf(chemin: Path) -> str:
    """Extrait le texte d'un PDF en appelant le worker isolé (subprocess).

    Validation rapide du magic header (%PDF-) avant d'appeler le worker.
    Le worker est soumis à des limites CPU/mémoire côté enfant ; ici on impose
    aussi un timeout parent pour éviter les blocages.
    """
    # lecture uniquement des premiers octets pour vérifier le magic header
    try:
        with chemin.open("rb") as f:
            header = f.read(5)
    except Exception as e:
        raise ValueError(f"Erreur lecture fichier {chemin.name}: {e}")

    if not header.startswith(b"%PDF-"):
        raise ValueError(f"{chemin.name} ne semble pas être un PDF (magic header absent)")

    cmd = [sys.executable, "-m", "cogni_os_00.pdf_worker", str(chemin)]
    # Le worker applique déjà 10s CPU + 200MB RAM ; on met un timeout parent
    WORKER_TIMEOUT = 15  # secondes, un peu au-dessus du CPU_TIME_SECONDS du worker

    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=WORKER_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(f"Extraction PDF timeout pour {chemin.name} (>{WORKER_TIMEOUT}s)")

    # préférer stdout (le worker renvoie JSON sur stdout), mais tolérer stderr si nécessaire
    out = proc.stdout.strip() or proc.stderr.strip()
    if not out:
        raise ValueError(f"Extraction PDF a échoué sans message pour {chemin.name}")

    try:
        res = json.loads(out)
    except Exception:
        # on n'expose pas toute la sortie brute en cas d'erreur, mais on signale le problème
        raise ValueError(f"Réponse JSON invalide du worker pour {chemin.name}")

    if not res.get("ok"):
        err = res.get("error") or "erreur inconnue du worker"
        raise ValueError(f"Extraction PDF a échoué pour {chemin.name}: {err}")

    text = res.get("text", "")
    if not text.strip():
        raise ValueError(f"PDF vide ou texte non extrait pour {chemin.name}")

    return text


def _verifier_taille(chemin: Path) -> None:
    """S1 : refus avant lecture si le fichier dépasse la borne."""
    taille = chemin.stat().st_size
    if taille > MAX_TAILLE_FICHIER_OCTETS:
        raise ValueError(
            f"Fichier trop volumineux : {chemin.name} fait {taille} octets, "
            f"limite = {MAX_TAILLE_FICHIER_OCTETS} octets"
        )


def _decouper_en_chunks(texte: str, taille: int = CHUNK_SIZE) -> List[str]:
    """Découpe un texte long en chunks, en coupant sur des fins de phrase si possible."""
    if len(texte) <= taille:
        return [texte]

    chunks = []
    debut = 0
    while debut < len(texte):
        fin = debut + taille
        if fin < len(texte):
            coupure = texte.rfind(". ", debut, fin)
            if coupure != -1 and coupure > debut:
                fin = coupure + 1
        chunks.append(texte[debut:fin].strip())
        debut = fin
    return [c for c in chunks if c]


def ingest_fichier(
    conn: sqlite3.Connection,
    chemin: Path,
    strict: bool = False,
) -> dict:
    """Importe un seul fichier .txt ou .pdf.

    Retourne un rapport {inseres, ignores, fichier, source_a_verifier}.
    Chaque chunk est dédupliqué silencieusement par empreinte SHA-256
    (clé unique (fichier_origine, contenu_hash)) : un contenu déjà
    présent n'est pas ré-inséré et est comptabilisé dans `ignores`.

    Lève ValueError sur : fichier trop gros, en-tête invalide en strict,
    PDF illisible, fichier vide. Toute erreur est tracée dans ingest_log.
    """
    _verifier_taille(chemin)

    if chemin.suffix.lower() == ".pdf":
        texte_brut = _extraire_texte_pdf(chemin)
        if not texte_brut:
            raise ValueError(f"PDF vide ou illisible (scan sans OCR ?) : {chemin.name}")
        texte, source, date_val, source_a_verifier = (
            texte_brut, "inconnue", Date.today(), True
        )
    else:
        # Contrôle anti-binaire : refuser un .txt qui contient des NUL bytes
        try:
            raw_start = chemin.read_bytes()[:4096]
        except Exception as e:
            raise ValueError(f"Erreur lecture fichier {chemin.name}: {e}")
        if b"\x00" in raw_start:
            raise ValueError(f"Fichier {chemin.name} semble binaire, refusé")
        try:
            contenu = chemin.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"Encodage invalide pour {chemin.name} (attendu UTF-8)")

        texte, source, date_val, source_a_verifier = _parse_fichier(
            contenu, chemin.name, strict=strict
        )

    chunks = _decouper_en_chunks(texte)
    if len(chunks) > MAX_CHUNKS_PAR_FICHIER:
        raise ValueError(
            f"Trop de chunks pour {chemin.name} : {len(chunks)} > {MAX_CHUNKS_PAR_FICHIER}"
        )

    inseres = 0
    ignores = 0
    for chunk_texte in chunks:
        contenu_hash = _calculer_hash(chunk_texte)
        article = ArticleChunk(
            texte=chunk_texte,
            source=source,
            date=date_val,
            fichier_origine=chemin.name,
            contenu_hash=contenu_hash,
            source_a_verifier=1 if source_a_verifier else 0,
        )
        try:
            add_article(conn, article)
            inseres += 1
        except sqlite3.IntegrityError:
            # Doublon (fichier, hash) : on n'insère pas, on compte.
            ignores += 1

    total_chunks = inseres + ignores
    if total_chunks > 0 and inseres == 0:
        # aucun chunk nouveau : signaler comme doublon complet
        log_ingest(
            conn,
            fichier=chemin.name,
            action="ignore_doublon",
            details=f"tous les chunks déjà connus (ignores={ignores})",
        )
    else:
        log_ingest(
            conn,
            fichier=chemin.name,
            action="importe" if inseres > 0 else "ignore_doublon",
            details=f"inseres={inseres}, ignores={ignores}, source_a_verifier={int(source_a_verifier)}",
        )

    return {
        "fichier": chemin.name,
        "inseres": inseres,
        "ignores": ignores,
        "source_a_verifier": source_a_verifier,
    }


def ingest_dossier(
    dossier: Path,
    db_path: Path = DB_PATH,
    strict: bool = False,
) -> dict:
    """Importe tous les .txt et .pdf d'un dossier. Ne s'arrête pas sur
    un fichier en échec : l'erreur est journalisée dans ingest_log et
    le rapport continue.

    Retourne {fichier: rapport} + une clé "_erreurs" si besoin.
    """
    rapport = {}
    erreurs = {}

    with get_connection(db_path) as conn:
        init_db(conn)
        fichiers = sorted(dossier.glob("*.txt")) + sorted(dossier.glob("*.pdf"))

        for chemin in fichiers:
            try:
                rapport[chemin.name] = ingest_fichier(conn, chemin, strict=strict)
            except Exception as e:
                erreurs[chemin.name] = str(e)
                log_ingest(
                    conn,
                    fichier=chemin.name,
                    action="erreur",
                    details=str(e),
                )

    if erreurs:
        rapport["_erreurs"] = erreurs
    return rapport


if __name__ == "__main__":
    dossier_articles = Path(__file__).parent / "articles"
    resultat = ingest_dossier(dossier_articles)
    print(resultat)






