# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Aperçu

COGNI_OS_00 est un système local de gestion de savoirs et d'articles en Python, 100 % hors-ligne. Tout est stocké dans une base SQLite unique (`cogni_os_00.db`). Le projet est en français — commentaires, docstrings, identifiants de sujet, libellés de verdict et commentaires de test sont en français ; merci de rester cohérent.

Le code suit une méthodologie de réponse calibrée décrite dans `instructions_cogni_os_00.md` (Modes Direct / Standard / Approfondi). Ce fichier n'est pas une consigne de développement mais un protocole de raisonnement à appliquer quand on répond à des questions dans ce projet.

## Commandes

Dépendances (à installer une fois) :
```bash
pip install pytest pypdf
```
SQLite est dans la stdlib — pas d'autre dépendance externe.

Lancer toute la suite de tests :
```bash
pytest Tests/ -v
```
Note : le dossier de tests s'appelle `Tests/` (avec T majuscule) — `pytest tests/` échouera à les découvrir. Le `conftest.py` ajoute la racine du projet au `sys.path`, donc pas besoin d'installer le package en mode editable.

Lancer un fichier de test ou un test précis :
```bash
pytest Tests/test_arbiter.py -v
pytest Tests/test_store.py::test_search_articles_ne_plante_pas_sur_syntaxe_speciale -v
```

Ingestion des articles locaux (lit `articles/*.txt` et `articles/*.pdf`, écrit dans la base) :
```bash
python -m cogni_os_00.ingest
```
(`faire_ingest.py` à la racine a été supprimé — voir `SECURITE.txt`, S5 — cette commande est désormais la seule voie d'ingestion.)

Interroger le système depuis un script :
```python
from cogni_os_00.interface import consulter
avis = consulter("Que sait-on du sevrage néonatal ?")
```

## Architecture

Le package `cogni_os_00/` est composé de modules à responsabilité unique, volontairement petits et indépendants :

- **`models.py`** — deux dataclasses seulement : `SavoirActuel` (affirmation horodatée, sourcée, avec `confiance` ∈ [0,1] et `sujet` clé de regroupement) et `ArticleChunk` (fragment d'article importé, `fichier_origine` permet de retrouver la source). `SavoirActuel.confiance` est borné à [0,1] par `__post_init__`.

- **`store.py`** — accès SQLite brut. Définit le `DB_PATH` par défaut (`cogni_os_00/cogni_os_00.db`), trois tables : `savoirs_actuels`, `articles`, et la table virtuelle FTS5 `articles_fts` synchronisée via trigger. `_nettoyer_requete_fts()` est essentiel : il transforme une question libre en requête FTS5 sûre (mots entre guillemets, joints par OR), car FTS5 interprète `sait-on`, `nouveau-né`, `:` comme de la syntaxe.

- **`ingest.py`** — import de fichiers `.txt` et `.pdf`. Format d'en-tête `.txt` attendu :
  ```
  SOURCE: <nom>
  DATE: <YYYY-MM-DD>
  ---
  <texte>
  ```
  Un fichier sans en-tête est quand même importé avec `source="inconnue"` et `date=Date.today()` (pas d'échec silencieux). Les PDFs passent par `pypdf` ; les pages illisibles (scans sans OCR) sont ignorées, pas fatales. Découpage en chunks de 800 caractères avec coupure préférée sur `". "`. `ingest_dossier()` continue sur erreur par fichier.

- **`memory.py`** — journal de session (`observations_session`), **volontairement séparé** des savoirs : une observation n'est pas arbitrable, pas de confiance, pas de sujet. C'est une trace chronologique pour reconstituer le contexte d'une future session. `init_memory_db()` est indépendant de `init_db()` (deux tables distinctes dans la même base).

- **`arbiter.py`** — arbitrage entre `SavoirActuel` du même sujet. Règle : tri par `confiance` puis `date` décroissante ; `SEUIL_CONTRADICTION_CONFIANCE = 0.15` — en dessous, l'arbitre **ne tranche pas** et renvoie `tranche=False` plutôt que de forcer un choix. Aucun savoir n'est jamais supprimé, les écartés restent dans `Verdict.ecartes` et donc consultables.

- **`lexique.py`** — détection de sujet par mots-clés, dict statique `LEXIQUE: Dict[str, List[str]]`. Volontairement fruste (sous-chaîne, insensible à la casse, sans scoring) en attendant une vraie extraction sémantique. **Fichier à éditer à la main** au fil des usages : chaque nouveau sujet arbitré dans la base mérite ses mots-clés ici. Si plusieurs sujets matchent un prompt, retourne `None` (on refuse l'ambiguïté, on ne devine pas).

- **`interface.py`** — point d'entrée `consulter(prompt, sujet=None, db_path=DB_PATH)`. Si `sujet` est fourni explicitement, on l'utilise. Sinon, on tente `lexique.detecter_sujet(prompt)`. Si aucun des deux ne résout, on retombe sur la recherche plein texte seule (avec `sujet_detecte="(non résolu — recherche textuelle uniquement)"` et `verdict=None`). Renvoie un `AvisCogniOS00` qui contient savoirs pertinents, articles FTS, verdict et `niveau_confiance` (`élevé` si `confiance >= 0.75`, `modéré` sinon, `faible` si non tranché, `inconnu` si pas de savoirs).

## Flux d'une requête `consulter()`

1. `lexique.detecter_sujet(prompt)` → sujet (ou `None`)
2. Si sujet résolu : `store.get_savoirs_par_sujet(conn, sujet)` → liste de `SavoirActuel`
3. Toujours : `store.search_articles(conn, prompt, limit=5)` (recherche FTS5, robuste à la ponctuation grâce à `_nettoyer_requete_fts`)
4. Si savoirs trouvés : `arbiter.arbitrer(savoirs)` → `Verdict(retenu, ecartes, tranche, raison)`
5. Calcul du `niveau_confiance` à partir du verdict

## Conventions

- **Pas de suppression en base** : un savoir écarté par l'arbitre reste lisible via `savoirs_pertinents` (les `ecartes` du verdict). Le système est explicitement révisable, pas autoritaire.
- **Code en français** : commentaires, docstrings, noms de variables métier (`savoirs`, `verdict`, `ecartes`). Les noms techniques standard (`conn`, `init_db`, `add_article`) restent en anglais.
- **Sujet = clé de regroupement** pour la détection de contradiction. Format snake_case (`sevrage_neonatal`). Cohérent entre `SavoirActuel.sujet`, le dict `LEXIQUE` dans `lexique.py`, et les recherches par sujet.
- **Tests au pluriel et capitalisés** : `Tests/` (pas `tests/`). Le `pytest` standard cherche `tests/` — d'où le chemin explicite ci-dessus.
- **Pas de réseau** : tout est local. N'ajouter aucune dépendance qui fasse des appels réseau sans raison impérieuse.
- **`confiance` bornée** : `SavoirActuel.__post_init__` clamp à [0,1], ne pas dupliquer cette logique ailleurs.
