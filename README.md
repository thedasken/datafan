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

## Ingestion Bronze hors production

Créez une fois un bucket Bronze dans SeaweedFS via son API S3, avec les
identifiants de `.env`. Passez ensuite son nom et les chemins des deux extraits
à la commande d’ingestion Python (via `uv`).

```bash
just up
just ingest datafan-bronze ./extraits/ldap.ldif ./extraits/rh.csv
```

La commande affiche les références `s3://` des Snapshots bruts au fur et à
mesure de leur écriture. Chaque objet conserve les octets de l’extrait, sa
source et la date d’ingestion en UTC. En cas d’échec, la commande retourne un
code non nul et indique sur stderr l’étape en échec et le nombre d’écritures
confirmées. Les objets déjà écrits sont conservés.

Depuis l’hôte, la commande utilise `http://127.0.0.1:8333`. Pour une exécution
sur le réseau Compose, définissez `DATAFAN_S3_ENDPOINT=http://s3:8333`.

## Tests du backend

Les tests `pytest` dans `app/backend/tests/` exercent le point d’entrée
opérateur et vérifient les Snapshots bruts via l’API S3. Utilisez des extraits
synthétiques et des buckets de test isolés dans le SeaweedFS de Compose. La
suite crée et supprime ses propres buckets.

```bash
just up
just test
just test tests/test_ingestion.py
```

## Auteurs

- [@thedasken](https://www.github.com/thedasken)
