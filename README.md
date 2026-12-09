# Échantillonnage de motifs en intervalles

Démonstrateur de méthodes de recherche pour explorer une table numérique par motifs. Un motif est un produit d’intervalles fermés, avec des bornes issues des valeurs observées. Sa couverture est l’ensemble des lignes qui satisfont les intervalles sur tous les attributs sélectionnés.

Avec (k_j) valeurs distinctes dans l’attribut (j), l’espace brut contient `∏ⱼ kⱼ(kⱼ+1)/2` motifs. Il suffit de quelques colonnes continues pour rendre une énumération exhaustive coûteuse. Le démonstrateur tire un nombre fixé de motifs avec remise, puis permet de comparer ce que chaque loi privilégie.

## Cas d’usage · maintenance industrielle

Dans Compose, la table PostgreSQL `sensors` contient des mesures synthétiques de température, vibration et pression. Sélectionnez les trois attributs et comparez FIPS et HFIPS pour repérer les plages fréquemment observées et celles qui couvrent de larges régions. Utilisez ensuite CFIPS avec une **borne inférieure de température > 65 °C** pour explorer les régimes chauds. Les motifs décrivent des sous-ensembles observés. Leur fréquence se rapporte à la table importée.

## Méthodes

| Méthode | Loi et comportement |
| --- | --- |
| FIPS | Probabilité proportionnelle à la fréquence du motif. |
| HFIPS | Probabilité proportionnelle à fréquence × hypervolume. Chaque attribut doit varier. |
| Aléatoire avec couverture | Ordre aléatoire des attributs, puis choix de bornes compatibles avec au moins une ligne. La loi dépend des lignes et de l’ordre des attributs. |
| Aléatoire sans garantie de couverture | Deux valeurs indépendantes par colonne, ordonnées en bornes. Un intervalle à deux bornes distinctes a deux fois le poids d’un intervalle dégénéré du même attribut. |
| CFIPS | Probabilité proportionnelle à la fréquence parmi les motifs admissibles. Les contraintes portent sur les intervalles et sont combinées par un ET. |
| FIPS avec rejet | Tirage FIPS, suivi du rejet des motifs qui violent les contraintes. |
| Aléatoire avec rejet | Tirage aléatoire avec couverture, suivi du même filtre. |

La **fréquence** est la fraction de lignes couvertes, l’**hypervolume** le produit des longueurs et la **couverture** la liste des indices de lignes à partir de zéro. Le CSV exporte la taille de la couverture, le JSON ses indices. Les bornes de la projection et des exports restent dans les unités d’origine. Lorsque min–max est activé, l’hypervolume est mesuré dans l’espace normalisé.

Le comparatif sépare le temps de préparation du temps par motif accepté. Il rapporte la part de motifs distincts, le Jaccard moyen par paire de couvertures et le taux de rejet lorsque applicable. Deux couvertures vides ont un Jaccard de 1. Les temps proviennent d’une mesure murale dans la CLI, avec validation du filtre à rejet incluse côté tirage. Le lancement du processus et la sérialisation JSON sont exclus.

## Interface

![Projection de motifs FIPS sur les attributs du jeu Iris](docs/screenshots/projection.png)

![Comparaison FIPS et HFIPS sur Iris](docs/screenshots/comparaison.png)

## Installation locale

Prérequis · Git, JDK 17, Maven et Python 3.11 ou plus récent.

```bash
sh sampler-cli/fetch_upstream.sh
mvn -B -f sampler-cli/pom.xml package
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

Démarrez l’API et l’interface dans deux terminaux, avec l’environnement virtuel actif.

```bash
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

```bash
streamlit run frontend/app.py --server.address=127.0.0.1
```

Streamlit écoute sur le port 8501 et l’API expose OpenAPI et une interface de test sur le port 8000 à `/docs`. Pour PostgreSQL, fournissez `SAMPLER_POSTGRES_URL` au processus API. SQLite s’importe comme un fichier autonome. L’ordre SQL est fixé par la clé primaire ou, à défaut, par les colonnes de la table. Pour un CSV, l’ordre du fichier est conservé.

## Installation Docker

```bash
docker compose up --build
```

Ouvrez l’interface sur le port local 7860. Compose démarre PostgreSQL, charge la table de capteurs et expose l’API localement sur le port 8000.

## Architecture et intégration Java

```mermaid
flowchart LR
    UI[Streamlit FR / EN] --> API[FastAPI]
    API --> SQL[SQLAlchemy · PostgreSQL / SQLite]
    API --> Queue[File de tâches bornée]
    Queue --> TSV[TSV validé et paramètres JSON]
    TSV --> Java[JAR Java 17]
    Java --> J[Motifs, mesures et temps au format JSON]
    J --> API
```

Le build lit des révisions amont épinglées. Il ajoute un package distinct à chaque groupe de classes dans les sources générées par Maven, afin que les deux définitions de `Database` et de `IP` coexistent dans un JAR. L’adaptateur initialise les données et les valeurs distinctes sans construire la représentation binaire des benchmarks. La CLI redirige les traces héritées vers la sortie d’erreur.

- **FIPS** utilise le code existant de `Constraint-Based-Sampling`. La version DKE exclut la valeur pivot des bornes inférieures lorsque son indice est positif. Sur la table du test statistique, cette version échoue à la loi de fréquence.
- **Tirage sans garantie de couverture** remplace les deux appels à `Math.random()` par un générateur d’instance initialisé avec la graine demandée. Les choix de bornes et leur tri sont conservés.
- **HFIPS** corrige un défaut du calcul du poids de la borne inférieure. Pour une borne `a` et des bornes supérieures admissibles `J`, le poids correct vaut `Σ(b − a)` pour `b ∈ J`. Le code amont soustrayait `|J| × a` pour chaque `b`. La correction autorisée est appliquée aux sources générées.
- **CFIPS et références à rejet** réutilisent les classes Java à graine fixée. Les boucles à rejet et le prédicat sur les bornes résident dans la CLI. Les tentatives sont plafonnées et la réponse indique si le nombre demandé a été atteint.

### Contrat CLI minimal

```json
{"version":1,"method":"fips","sampleCount":100,"seed":28,"attributes":["x","y"],"constraints":[]}
```

```bash
java -jar sampler-cli/target/sampler-cli.jar donnees.tsv parametres.json
```

Les paramètres et les bornes suivent l’ordre de `attributes`. Les opérateurs de contrainte sont `INCLUDE`, `EXCLUDE`, `GT`, `GTE`, `LT` et `LTE`. Le résultat contient les motifs, deux durées en nanosecondes et les compteurs. Une requête invalide produit un objet JSON d’erreur et un code de sortie 2. À graine égale, les motifs sont reproductibles avec les mêmes données ordonnées, paramètres et versions des moteurs.

## Tests

```bash
mvn -B -f sampler-cli/pom.xml verify
pytest
ruff check .
mypy
```

JUnit couvre la CLI et les lois de tirage sur des données énumérables. Le χ² compare les effectifs observés aux fréquences théoriques à graine fixée. Les intervalles de poids nul pour HFIPS sont vérifiés séparément. Pytest exerce CSV, SQLite, normalisation, contraintes, comparaison et timeout, avec un appel au JAR dans le parcours d’intégration.

## Déploiement et limites

Le [guide de déploiement](docs/deploiement.md) décrit GitHub et Render Free. Une tâche dispose de 45 secondes d’exécution. L’API accepte jusqu’à 5 Mio par fichier, 5 000 lignes, 12 attributs sélectionnés et 500 motifs par méthode, dans la limite de 200 000 indices de couverture potentiels cumulés par tâche. Les données et résultats expirent après 15 minutes. L’API utilise un seul processus et exécute un job à la fois.

## Références et droits

- D. Bekkoucha, L. Diop, A. Ouali, B. Crémilleux et P. Boizumault. *Efficiently sampling interval patterns from numerical databases*. Data & Knowledge Engineering 163, 102566, 2026. [Article](https://doi.org/10.1016/j.datak.2026.102566)
- [Interval-Patterns-Sampling](https://github.com/djawed-bkh/Interval-Patterns-Sampling/tree/70bd7841dd9325e363d0ec5a10dc5f2659922005) et [Constraint-Based-Sampling](https://github.com/djawed-bkh/Constraint-Based-Sampling/tree/4dfa9830d50364246337acd77772609f9f020e33)
- [Provenance des exemples](examples/README.md) et [droits et licences](LICENSE.md)
