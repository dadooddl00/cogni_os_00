$pr = @'
Contexte
- Remplace l’extraction PDF directe par un worker isolé (subprocess) pour éviter les blocages / exceptions pypdf et pour appliquer un timeout CPU/mémoire côté worker.
- Ajoute protections S1 : refus des .txt contenant des NUL bytes, limite de taille par fichier (50 MB) et limite du nombre de chunks (5000).
- Implémente déduplication par empreinte SHA‑256 par chunk.
- Corrige la tokenisation pour FTS (r"[^\W\d_]+") et normalise les messages d’erreur pour la portabilité (encodage).

Changements majeurs
- cogni_os_00/ingest.py — extraction via cogni_os_00.pdf_worker, contrôles anti‑binaire, limites, messages normalisés.
- cogni_os_00/store.py — regex de tokenisation FTS corrigée.
- cogni_os_00/pdf_worker.py — worker utilisé pour extraction (doit être présent).
- tests — sécurité renforcée et nouvelles assertions.

Tests
- Exécution locale : 61 passed.
- Commande pour reproduire : pytest -q

Checklist avant merge
- [ ] Revue sécurité/timeouts
- [ ] Vérifier CI (runners)
- [ ] Archiver backups locaux si nécessaire
'@

$pr | Set-Content -Path .\PR_BODY.md -Encoding UTF8