# DATA FAN

DATA FAN est une plateforme souveraine qui centralise et harmonise les référentiels de grades et d’unités ainsi que les données de profil des personnels. Les applications métier consultent ces données en lecture seule, selon les droits de leur rôle applicatif.

## Périmètre du projet

**MVP.** Un pull quotidien récupère trois extraits CSV simulés de Gouv, SI RH et LDAP. Le bronze conserve les extraits bruts dans un stockage S3 auto-hébergé. Le silver valide et harmonise les données dans PostgreSQL avec des mappings versionnés. Le gold publie l’état courant à la date du pull. L’API prévue expose `GET /grades`, `GET /unites` et `GET /personnels`, avec une clé d’API par rôle applicatif, une projection de colonnes pour les personnels et des requêtes conditionnelles par ETag. [Spécification et critères d’acceptation du MVP](https://github.com/thedasken/datafan/issues/1)

**Projet complet.** L’architecture cible ajoute la source PAr, la publication d’événements via un broker et une outbox, l’authentification OIDC, la réplication pour les applications embarquées et des outils d’administration et d’observabilité. [Architecture cible et cadrage](datafan.html)

## Développement local

L’environnement local comprend SeaweedFS pour le stockage S3 et PostgreSQL pour la base de données.

1. Installer Docker avec Compose, `just` et OpenSSL.
2. Lancer `just generate-secrets`. Reporter les trois valeurs affichées dans un fichier local `.env` à la racine.

   | Variable | Valeur |
   | --- | --- |
   | `AWS_ACCESS_KEY_ID` | Valeur affichée pour « SeaweedFS Access Key » |
   | `AWS_SECRET_ACCESS_KEY` | Valeur affichée pour « SeaweedFS Secret Key » |
   | `POSTGRES_PASSWORD` | Valeur affichée pour « PostgreSQL Password » |
   | `POSTGRES_USER` | `datafan` |
   | `POSTGRES_DB` | `datafan` |

   Garder le fichier `.env` en local, hors du suivi Git.

3. Lancer `docker compose config -q` pour valider la configuration, puis `just up` pour démarrer les services. Vérifier leur état avec `just ps`.

Les services et leurs paramètres sont définis dans [compose.yml](compose.yml). `just --list` affiche les recettes disponibles dans le [justfile](justfile).

## Contribuer

1. **Périmètre et tests.** Lire les critères d’acceptation du ticket MVP avant d’implémenter une fonctionnalité. Vérifier les comportements à la frontière de bout en bout, du pull de CSV simulés aux réponses HTTP.
2. **Vocabulaire.** Utiliser les termes du domaine dans le code, les tests et les tickets. Le NID reste interne à DATA FAN. L’`uid` est la seule clé de personne exposée aux consommateurs autorisés. [Glossaire](GLOSSARY.md)
3. **Transformation.** Avant de modifier la sélection des extraits ou la traçabilité, vérifier les décisions sur le rejet de run et la version des mappings. [ADR 0001 sur les extraits du jour](docs/adr/0001-pas-de-repli-sur-fichier-precedent.md) · [ADR 0002 sur le lineage des mappings](docs/adr/0002-version-des-mappings-dans-le-lineage.md)
4. **Agents.** Consulter les instructions du dépôt pour le suivi des tickets, les labels de triage et la lecture de la documentation du domaine. [AGENTS.md](AGENTS.md)
