# Publier le démonstrateur sur Render Free

GitHub conserve le code et exécute les contrôles CI. Render construit le Dockerfile, démarre Streamlit et fournit l’adresse publique à mettre sur le CV. FastAPI écoute sur l’interface locale du conteneur. Les visiteurs peuvent utiliser les exemples, CSV et SQLite sans service de base de données supplémentaire.

## 1. Créer le dépôt GitHub

Si vous avez reçu le fichier `numerical-interval-sampling.bundle`, clonez-le avec
`git clone numerical-interval-sampling.bundle numerical-interval-sampling` puis
placez-vous dans ce dossier. Le bundle contient déjà le premier commit et les gitlinks.
Après la création du dépôt GitHub, remplacez l’origine locale avec
`git remote set-url origin https://github.com/VOTRE_COMPTE/numerical-interval-sampling.git`
et poussez `main` avec `git push -u origin main`. L’installation utilise ensuite
`git submodule update --init --recursive`.

Pour partir des fichiers du projet, suivez les étapes ci-dessous.

1. Dans GitHub, créez un dépôt, par exemple `numerical-interval-sampling`. Laissez-le vide et choisissez sa visibilité selon le public prévu pour le code.
2. Depuis le dossier du projet, assurez-vous avec `git status` que vous êtes dans un dépôt Git. Si la session de travail a livré les fichiers sans dépôt initialisé, lancez `git init -b main` depuis un terminal avec accès en écriture à `.git`.
3. Préparez les dépôts amont. Le fichier `.gitmodules` déclare leurs URL. Si les deux chemins sont déjà enregistrés comme gitlinks dans votre dépôt, la première commande initialise les sous-modules.

   ```bash
   git submodule update --init --recursive
   sh sampler-cli/fetch_upstream.sh
   git add .gitmodules upstream/interval-patterns-sampling upstream/constraint-based-sampling
   git ls-files --stage upstream
   ```

   Vérifiez que les deux entrées sont en mode `160000` et portent les révisions `70bd784…` et `4dfa983…`. Les dépôts sont ensuite installables avec `git clone --recurse-submodules`. Le Dockerfile sait également récupérer les révisions épinglées directement lors de son build.

4. Vérifiez le contenu avant publication, puis créez le commit et poussez-le depuis un compte GitHub autorisé.

   ```bash
   git add .
   git status --short
   git commit -m "Add interval pattern sampling demonstrator"
   git remote add origin https://github.com/VOTRE_COMPTE/numerical-interval-sampling.git
   git push -u origin main
   ```

5. Dans l’onglet **Actions**, vérifiez le résultat des contrôles Java, Python et Docker.

## 2. Créer le service Render

1. Ouvrez le tableau de bord Render. Choisissez **New → Web Service**.
2. Connectez GitHub à Render et accordez l’accès au dépôt choisi. Sélectionnez la branche `main`.
3. Choisissez le langage **Docker** et l’instance **Free**. Utilisez le Dockerfile racine et laissez la commande de démarrage fournie par l’image. Pour le contrôle de santé, utilisez `/_stcore/health`.
4. Créez le service et suivez le build dans l’onglet des événements. Streamlit écoute sur `PORT`, avec 7860 comme valeur par défaut.
5. Ouvrez l’adresse `onrender.com` fournie. Essayez **Exemple → Iris → Lancer le tirage**, vérifiez la projection et les exports, puis lancez une comparaison FIPS/HFIPS. Testez également une relance après mise en veille.

Le plan gratuit met le service en veille après 15 minutes d’inactivité. Le premier accès peut donc prendre environ une minute. Les tâches et données importées restent temporaires et sont perdues au redémarrage. [Documentation Render Free](https://render.com/docs/free) · [Déploiement Docker sur Render](https://render.com/docs/docker)

## 3. Activer PostgreSQL si souhaité

Ajoutez `SAMPLER_POSTGRES_URL` comme variable secrète du service Render et utilisez un compte PostgreSQL en lecture seule sur un schéma de démonstration. La connexion correspond à une source choisie par le déployeur. L’interface liste ses tables. Une base Render Postgres gratuite expire après 30 jours. Compose fournit PostgreSQL pour démontrer ce parcours en local.

Pour démarrer exactement comme Render avec Docker en local, exécutez `docker build -t interval-sampling .` puis `docker run --rm -p 127.0.0.1:7860:7860 interval-sampling`.
