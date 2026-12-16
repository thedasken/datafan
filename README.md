# DATA FAN

DATA FAN est une plateforme souveraine qui centralise et harmonise les référentiels de grades et d’unités ainsi que les données de profil des personnels. Les applications métier consultent ces données en lecture seule, selon les droits de leur rôle applicatif.

## Périmètre du projet

**MVP.** Un pull quotidien récupère trois extraits CSV simulés de Gouv, SI RH et LDAP. Le bronze conserve les extraits bruts dans un stockage S3 auto-hébergé. Le silver valide et harmonise les données dans PostgreSQL avec des mappings versionnés. Le gold publie l’état courant à la date du pull. L’API prévue expose `GET /grades`, `GET /unites` et `GET /personnels`, avec une clé d’API par rôle applicatif, une projection de colonnes pour les personnels et des requêtes conditionnelles par ETag. [Spécification et critères d’acceptation du MVP](https://github.com/thedasken/datafan/issues/1)

**Projet complet.** L’architecture cible ajoute la source PAr, la publication d’événements via un broker et une outbox, l’authentification OIDC, la réplication pour les applications embarquées et des outils d’administration et d’observabilité. [Architecture cible et cadrage](datafan.html)

## Développement local

L’environnement local comprend SeaweedFS pour le stockage S3, PostgreSQL et l’API FastAPI. Le pipeline publie les référentiels des grades et des unités à partir de trois extraits simulés.

1. Installer Docker avec Compose, `just` et OpenSSL. Python 3.14 permet de lancer les tests d’intégration depuis l’hôte.
2. Lancer `just generate-secrets`. Reporter les trois valeurs affichées dans un fichier local `.env` à la racine.

   | Variable | Valeur |
   | --- | --- |
   | `AWS_ACCESS_KEY_ID` | Valeur affichée pour « SeaweedFS Access Key » |
   | `AWS_SECRET_ACCESS_KEY` | Valeur affichée pour « SeaweedFS Secret Key » |
   | `POSTGRES_PASSWORD` | Valeur affichée pour « PostgreSQL Password » |
   | `POSTGRES_USER` | `datafan` |
   | `POSTGRES_DB` | `datafan` |
   | `COMPOSE_PROJECT_NAME` | Un nom propre à ce checkout, par exemple `datafan-grades` |

   Garder le fichier `.env` en local, hors du suivi Git. Pour la démonstration locale, ajouter les rôles fictifs suivants dans le même fichier.

   ```dotenv
   DATAFAN_API_ROLES='{"grades":{"key":"cle-factice-grades","endpoints":["/grades"]},"unites":{"key":"cle-factice-unites","endpoints":["/unites"]}}'
   ```

3. Lancer `docker compose config -q` pour valider la configuration, puis `docker compose up -d --build --wait` pour démarrer les services. Vérifier leur état avec `just ps`.
4. Lancer le pull et consulter les référentiels publiés.

   ```sh
   docker compose run --rm --no-deps -T -v "$PWD/examples/extraits:/sources:ro" api \
     python -m datafan.pipeline --date 2027-01-15 --sources /sources
   curl -fsS -H 'X-API-Key: cle-factice-grades' http://127.0.0.1:8000/grades
   curl -fsS -H 'X-API-Key: cle-factice-unites' http://127.0.0.1:8000/unites
   ```

   Les réponses contiennent les grades fictifs `G1` et `G2` et les unités fictives `U1` et `U2`. Les [exemples CSV](examples/extraits) décrivent le format de démonstration. Gouv fournit les colonnes `type`, `code`, `abreviation` et `libelle`. Le pipeline charge les lignes de type `grade` et `unite` dans le silver, puis publie les deux référentiels dans le même run gold. Les trois extraits complets sont conservés dans le bronze.

Les services et leurs paramètres sont définis dans [compose.yml](compose.yml). `just --list` affiche les recettes disponibles dans le [justfile](justfile).

Les tests de bout en bout utilisent des projets Compose temporaires avec leurs propres volumes et ports HTTP. Les projets sont supprimés en fin de test. Pendant une correction, cibler la méthode de test par son nom qualifié.

```sh
python3 -m unittest tests.test_pipeline_e2e.FirstUnitsPublicationEndToEnd.test_unites_indisponibles_jusqua_la_premiere_publication -v
```

Lancer la suite complète sur les changements finaux. Chaque pull request exécute la même commande.

```sh
just test-e2e
```

## Contribuer

1. **Périmètre et tests.** Lire les critères d’acceptation du ticket MVP avant d’implémenter une fonctionnalité. Vérifier les comportements à la frontière de bout en bout, du pull de CSV simulés aux réponses HTTP. Pour un nouvel endpoint gold, partir d’une base vierge et tester la réponse après l’échec du premier pull, puis après une première publication réussie avec un résultat vide si ce cas est valide.
2. **Vocabulaire.** Utiliser les termes du domaine dans le code, les tests et les tickets. Le NID reste interne à DATA FAN. L’`uid` est la seule clé de personne exposée aux consommateurs autorisés. [Glossaire](GLOSSARY.md)
3. **Transformation.** Avant de modifier la sélection des extraits ou la traçabilité, vérifier les décisions sur le rejet de run et la version des mappings. [ADR 0001 sur les extraits du jour](docs/adr/0001-pas-de-repli-sur-fichier-precedent.md) · [ADR 0002 sur le lineage des mappings](docs/adr/0002-version-des-mappings-dans-le-lineage.md)
4. **Agents.** Consulter les instructions du dépôt pour le suivi des tickets, les labels de triage et la lecture de la documentation du domaine. [AGENTS.md](AGENTS.md)
