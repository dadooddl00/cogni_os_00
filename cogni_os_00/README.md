<<<<<<< HEAD
# COGNI-OS_00

Système local de gestion de savoirs et d'articles, avec arbitrage automatique
en cas de contradiction. Fonctionne sans réseau — tout est stocké en SQLite.

## Structure

```
cogni-os/
├── README.md
├── instructions_cogni_os_00.md
├── cogni_os_00/
│   ├── __init__.py
│   ├── models.py       # SavoirActuel, ArticleChunk
│   ├── store.py         # accès SQLite (savoirs + articles + FTS5)
│   ├── ingest.py         # import de fichiers .txt en articles
│   ├── memory.py       # journal de session (indépendant des savoirs)
│   ├── arbiter.py         # arbitrage entre savoirs contradictoires
│   ├── lexique.py         # détection de sujet par mots-clés
│   ├── interface.py     # point d'entrée : consulter()
│   └── cogni_os_00.db    # base SQLite (créée automatiquement)
└── tests/
    ├── conftest.py
    ├── test_ingest.py
    ├── test_store.py
    ├── test_arbiter.py
    ├── test_lexique.py
    ├── test_interface.py
    └── test_memory.py
```

## Installation

```bash
pip install pytest pypdf
```

Aucune autre dépendance externe (SQLite est inclus dans la bibliothèque standard Python).

## Utilisation rapide

```python
from cogni_os_00.interface import consulter

avis = consulter("Que sait-on du sevrage néonatal ?")
print(avis.sujet_detecte)
print(avis.niveau_confiance)
print(avis.verdict)
```

Importer des articles locaux :

```bash
python -m cogni_os_00.ingest
```
(lit les fichiers `.txt` et `.pdf` du dossier `articles/` à la racine, avec déduplication par empreinte SHA-256 — relancer l'ingest sur un fichier déjà connu est un no-op silencieux)

## Tests

Depuis la racine `cogni-os/` :

```bash
pytest Tests/ -v
```

Note : le dossier s'appelle `Tests/` (avec T majuscule) — `pytest tests/` ne trouvera rien. `conftest.py` ajoute la racine du projet au `sys.path`, donc aucune installation en mode editable n'est nécessaire.

## Concepts clés

- **SavoirActuel** : affirmation horodatée, sourcée, avec un score de confiance (0–1) — révisable, jamais figée.
- **ArticleChunk** : fragment de texte encyclopédique importé, indexé en FTS5 pour la recherche plein texte.
- **Arbitrage** : en cas de savoirs contradictoires sur un même sujet, tranche par confiance puis fraîcheur ; rien n'est supprimé, un savoir écarté reste consultable.
- **Lexique** : détection simple de sujet par mots-clés, en attendant une extraction plus fine (LLM).

## Statut

Le cœur du système (store, arbiter, ingest, lexique, interface, memory) est couvert par une suite de tests. Voir `instructions_cogni_os_00.md` pour le protocole de calibrage des réponses (Direct / Standard / Approfondi) utilisé dans ce projet.
=======
# cogni_os_00
>>>>>>> origin/main
