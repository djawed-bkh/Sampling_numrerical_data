# Jeux de données

Les fichiers TSV `.dat` proviennent du dossier `benchmark/` de [la révision 70bd784](https://github.com/djawed-bkh/Interval-Patterns-Sampling/tree/70bd784/benchmark). L’application utilise les versions préparées du benchmark, y compris leurs noms de colonnes et éventuels recodages.

| Fichier | Lignes | Données d’origine |
| --- | ---: | --- |
| `Iris.dat` | 150 | R. A. Fisher, [Iris](https://archive.ics.uci.edu/dataset/53/iris). La classe `species` a été codée numériquement. |
| `glass.dat` | 213 | B. German, [Glass Identification](https://archive.ics.uci.edu/dataset/42/glass+identification). |
| `yacht.dat` | 308 | I. Tsanas et A. Xifara, [Yacht Hydrodynamics](https://archive.ics.uci.edu/dataset/243/yacht+hydrodynamics). |

Les fiches UCI indiquent la licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) pour les jeux d’origine. La copie des fichiers du benchmark a été autorisée pour le démonstrateur. `sensors.sql` génère un jeu synthétique pour le parcours PostgreSQL dans Compose.
