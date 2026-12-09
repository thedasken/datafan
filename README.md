# DATA FAN

Projet de Master Data Management (MDM) visant à centraliser les données issues de sources externes dans une base de données qui sera utilisée comme source de référence consolidée pour les données référentielles des applications métier déployées.

## Fonctionnalités

- Récupération de données issues de sources externes
- Stockage de la donnée brute (raw data) dans un espace de stockage compatible S3
- Normalisation des données pour intégration dans un schéma d'une base de données relationnelle.
- Dénormalisation dans un schéma séparé de la base de données pour viser une architecture médaillon afin de construire des data products et faciliter les opérations de Business Intelligence (BI)
- Application web d'exposition des données permettant de sélectionner les données à télécharger pour les intégrer dans la base de données d'une application (selon autorisation)

## Installer localement

Cloner le projet

```bash
git clone https://github.com/thedasken/datafan.git
cd datafan
```

Les commandes du projet sont centralisées dans un [`justfile`](https://github.com/casey/just). Installez [`just`](https://github.com/casey/just#installation) puis lancez `just` pour lister les recettes disponibles.

Générer les secrets locaux et les recopier dans un fichier `.env` (ignoré par Git) :

```bash
just generate-secrets
cp .env.example .env
```

Démarrer l'environnement docker compose :

```bash
just up
```

Cette commande lance tous les composants nécessaires pour faire tourner l'application sur votre machine.

Quelques commandes utiles :

| Commande | Effet |
| --- | --- |
| `just up` | Démarre le stack en arrière-plan |
| `just down` | Arrête le stack |
| `just ps` | Affiche l'état des conteneurs |
| `just logs` | Affiche les logs des conteneurs |
| `just psql` | Ouvre un shell `psql` sur la base applicative |
| `just generate-secrets` | Génère des secrets locaux à recopier dans `.env` |

## Auteurs

- [@thedasken](https://www.github.com/thedasken)