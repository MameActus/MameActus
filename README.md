# MAME ACTUS : site public + studio privé

## Ce qui fonctionne
- Site public avec articles publiés et sources.
- Authentification administrateur avec mot de passe haché, cookie HttpOnly et jetons CSRF sur les formulaires.
- SQLite persistant si DATABASE_PATH pointe vers un disque persistant.
- Collecte manuelle de flux RTBF et de résultats Google Actualités RSS (qui agrègent plusieurs médias).
- Liste de sujets à vérifier, recoupés ou écartés.
- Brouillons puis publication explicite ; deux domaines sources distincts sont exigés.

**Limite majeure :** aucune IA ne vérifie automatiquement la véracité des faits. Deux domaines ne prouvent pas l'indépendance des sources. Ne jamais publier sans lecture et vérification humaine. Les flux peuvent changer ou devenir indisponibles.

## Démarrage local
1. Installer Python 3.11+ et exécuter `pip install -r requirements.txt`.
2. Configurer `ADMIN_USER`, `ADMIN_PASSWORD` (12 caractères minimum), `SECRET_KEY` (long et aléatoire) et `DATABASE_PATH` dans les variables d'environnement. **Ne jamais mettre de vrais secrets dans le code ni sur GitHub.**
3. En local, définir `COOKIE_SECURE=0` puis lancer `python app.py`.
4. Ouvrir `http://127.0.0.1:5000` ; studio sur `/login`.
5. Pour la production HTTPS, définir `COOKIE_SECURE=1`.

## Mettre en ligne
- Créer un dépôt privé contenant ce dossier, sans fichier `.env` ni base SQLite.
- Sur un hébergeur Python compatible (Render, Railway, VPS), installer avec `pip install -r requirements.txt`, démarrer avec `gunicorn --bind 0.0.0.0:$PORT app:app`.
- Ajouter les variables d'environnement et **un volume disque persistant** monté au chemin correspondant à `DATABASE_PATH`. Sans volume, les articles peuvent disparaître au redéploiement.
- Associer un domaine personnel et activer HTTPS depuis le panneau de l'hébergeur.
- Sauvegarder régulièrement la base SQLite, protéger l'accès au compte d'hébergement et activer la double authentification chez le fournisseur.

## Avant un lancement public important
Ajouter limitation des tentatives de connexion, journalisation, sauvegardes automatiques, gestion des mots de passe, politique de confidentialité/cookies adaptée à la Belgique et à l'UE, tests de sécurité et revue juridique des droits de reproduction. Pour un trafic élevé, préférer PostgreSQL à SQLite. L'application n'est pas un service d'actualités certifié en temps réel.
