# DATA FAN

DATA FAN est une plateforme souveraine qui centralise et harmonise les référentiels de grades et d’unités ainsi que les données de profil des personnels. Les applications métier consultent ces données en lecture seule, selon les droits de leur rôle applicatif.

## Périmètre du projet

**MVP.** Un pull quotidien récupère trois extraits CSV simulés de Gouv, SI RH et LDAP. Le bronze conserve les extraits bruts dans un stockage S3 auto-hébergé. Le silver valide et harmonise les données dans PostgreSQL avec des mappings versionnés. Le gold publie l’état courant à la date du pull. L’API prévue expose `GET /grades`, `GET /unites` et `GET /personnels`, avec une clé d’API par rôle applicatif, une projection de colonnes pour les personnels et des requêtes conditionnelles par ETag. [Spécification et critères d’acceptation du MVP](https://github.com/thedasken/datafan/issues/1)

**Projet complet.** L’architecture cible ajoute la source PAr, la publication d’événements via un broker et une outbox, l’authentification OIDC, la réplication pour les applications embarquées et des outils d’administration et d’observabilité. [Architecture cible et cadrage](datafan.html)

## Développement local

L’environnement local comprend SeaweedFS pour le stockage S3, PostgreSQL et l’API FastAPI. Le pipeline publie les référentiels des grades et des unités ainsi que les personnels rapprochés à partir de trois extraits simulés.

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
   DATAFAN_API_ROLES='{"grades":{"key":"cle-factice-grades","endpoints":["/grades"]},"unites":{"key":"cle-factice-unites","endpoints":["/unites"]},"Annuaire Démo":{"key":"cle-factice-annuaire","endpoints":["/personnels"],"projection":["uid","code_grade","code_unite"]}}'
   ```

3. Lancer `docker compose config -q` pour valider la configuration, puis `docker compose up -d --build --wait` pour démarrer les services. Vérifier leur état avec `just ps`.
4. Lancer le pull et consulter les données publiées.

   ```sh
   docker compose run --rm --no-deps -T -v "$PWD/examples/extraits:/sources:ro" api \
     python -m datafan.pipeline --date 2027-01-15 --sources /sources
   curl -fsS -H 'X-API-Key: cle-factice-grades' http://127.0.0.1:8000/grades
   curl -fsS -H 'X-API-Key: cle-factice-unites' http://127.0.0.1:8000/unites
   curl -fsS --compressed -H 'X-API-Key: cle-factice-annuaire' http://127.0.0.1:8000/personnels
   ```

   Les réponses contiennent les grades fictifs `G1` et `G2`, les unités fictives `U1` et `U2` et le personnel `d.demo` de grade `G1`, affecté à `U1`. Le même run gold publie les trois tables. Le bronze conserve les trois extraits complets.

### Contrat des extraits de démonstration

Les [exemples CSV](examples/extraits) utilisent des identifiants fictifs. Chaque extrait commence par l’en-tête du tableau ci-dessous. Un extrait avec son seul en-tête représente une source vide.

| Source | En-tête | Contenu |
| --- | --- | --- |
| Gouv | `type,code,abreviation,libelle` | Un enregistrement par ligne physique pour chaque code de type `grade` ou `unite`. |
| SI RH | `nid,code_grade,code_unite,date_debut,date_fin` | Une ligne par affectation. Répéter le NID et le grade à chaque affectation du même personnel. Les dates de début sont distinctes par NID. Pour un personnel sans affectation, laisser vides le code d’unité et les deux dates. |
| LDAP | `nid,uid` | Une ligne par compte. Une ligne sans NID représente une adresse fonctionnelle et est ignorée. |

Dans Gouv, les champs peuvent contenir des virgules entre guillemets et des guillemets doublés. Les retours à la ligne sont interdits dans les champs, même entre guillemets. Les lignes vides après l’en-tête sont ignorées. Cette règle s’applique uniquement à Gouv. [ADR 0003](docs/adr/0003-csv-gouv-par-ligne-physique.md)

Le silver applique le [mapping versionné](datafan/mappings.json) aux codes SI RH et rapproche SI RH et LDAP par NID. Par exemple, `RH-G1` devient `G1` et `RH-U1` devient `U1`. Il conserve les personnels SI RH sans correspondance LDAP et les dates métier de leurs affectations.

Les dates utilisent le format `AAAA-MM-JJ`. Une affectation est courante de sa date de début à sa date de fin, toutes deux incluses. Une fin vide indique une affectation sans fin connue. Si plusieurs affectations s’appliquent à la date du pull, celle qui a commencé le plus récemment est retenue.

`GET /personnels` renvoie un tableau trié par `uid` pour les personnels SI RH ayant une correspondance LDAP. Annuaire Démo reçoit les trois colonnes `uid`, `code_grade` et `code_unite`, où `code_unite` vaut `null` en l’absence d’affectation courante. Chaque rôle autorisé sur cet endpoint configure une projection non vide parmi ces colonnes, par exemple `["uid"]`. L’endpoint renvoie `503` jusqu’à sa première publication réussie. Une publication vide renvoie `200` et `[]`.

Chaque endpoint renvoie le snapshot complet en une seule réponse. Avec `Accept-Encoding: gzip`, le corps JSON est compressé et la réponse indique `Content-Encoding: gzip`. Les réponses `200` et `304` portent `Cache-Control: private`. Après publication, elles portent également l’ETag faible du gold. Pour un même endpoint et une même clé d’API, renvoyer cet ETag dans `If-None-Match` permet d’obtenir un `304` sans corps si le snapshot est inchangé.

Les services et leurs paramètres sont définis dans [compose.yml](compose.yml). `just --list` affiche les recettes disponibles dans le [justfile](justfile).

### Démarrer sans accès à Internet

Sur une machine connectée de même architecture que la cible, lancer `just offline-pack`. Transférer `datafan-images.tar` et le checkout de la même révision sur la cible. Après avoir configuré son fichier `.env` comme ci-dessus, lancer `just offline-up`, puis exécuter la commande du pull. Les deux recettes acceptent un chemin d’archive en argument.

### Rejouer les transformations

Après avoir modifié le fichier `datafan/mappings.json` et sa version, reconstruire l’image (`docker compose build api`) puis rejouer les extraits liés au dernier run silver de la date, sans nouvelle ingestion :

```sh
docker compose run --rm --no-deps -T api python -m datafan.pipeline --date 2027-01-15 --replay
```

Le rejeu utilise exactement les entrées enregistrées pour ce run, y compris si une source manquait. Pour reconstruire uniquement le gold depuis le silver réussi courant :

```sh
docker compose run --rm --no-deps -T api python -m datafan.pipeline --gold-only
```

Chaque publication gold référence son run silver parent. Les lignes `exploit` identifient le dernier run gold ; ses entrées bronze et la version des mappings se retrouvent via le run silver parent et `transform_run_inputs`.

### Consulter un rapport de rejet

Si un extrait du pull manque ou contient des erreurs, la commande se termine en échec et affiche le numéro du run silver rejeté. Les extraits disponibles restent dans le bronze et l’API continue de servir la dernière publication réussie. Après correction à la source, relancer le pull avec la même date.

Après un en-tête Gouv valide, chaque ligne est vérifiée indépendamment. Un guillemet ouvert en fin de ligne produit un rejet `file` sur cette ligne et la validation reprend à la ligne suivante. Un couple type/code lisible reste pris en compte pour les contrôles SI RH même si sa ligne est invalide, par exemple si le libellé est vide. En l’absence d’une déclaration identifiable du type attendu dans l’extrait du jour, le rapport signale un rejet `cross_source` pour la référence mappée.

Dans `just psql`, remplacer `42` par le numéro affiché pour consulter le rapport.

```sql
\set run_id 42
SELECT scope, source, ingestion_run_id, line_number, raw_line, rule, detail
FROM rejects
WHERE transform_run_id = :run_id
ORDER BY reject_id;
```

### Tests

Pour une correction de validation, lancer `just test-validation`. Ces tests vérifient les diagnostics du SI RH et de LDAP ainsi que les rejets SI RH liés aux références Gouv, sans démarrer Compose.

Si une correction modifie un rapport de rejet, reproduire le cas dans `test-validation` et vérifier la liste exacte des diagnostics, y compris les rejets qui doivent être absents. Si la correction change la façon de reconnaître un enregistrement, faire valider le contrat CSV avant de modifier le lecteur.

Les tests de bout en bout utilisent des projets Compose temporaires avec leurs propres volumes et ports HTTP. Les projets sont supprimés en fin de test. Pendant une correction, cibler la méthode de test par son nom qualifié.

```sh
python3 -m unittest tests.test_pipeline_e2e.FirstUnitsPublicationEndToEnd.test_unites_indisponibles_jusqua_la_premiere_publication -v
```

Garder les tests ciblés pendant les corrections de revue, puis lancer la suite de bout en bout sur la révision finale. La suite exécute deux classes Compose en parallèle. Utiliser `just test-e2e 1` pour une exécution séquentielle. Avec `Ctrl+C`, les classes en attente sont annulées et les classes actives terminent leur nettoyage.

Sur chaque pull request, la CI lance `just test-validation`, `just type-check` et `just test-e2e`. Le contrôle de types utilise `uv` et les dépendances verrouillées du projet.

```sh
just test-e2e
```

## Contribuer

1. **Périmètre et tests.** Lire les critères d’acceptation du ticket MVP avant d’implémenter une fonctionnalité. Vérifier les comportements à la frontière de bout en bout, du pull de CSV simulés aux réponses HTTP. Pour un nouvel endpoint gold, partir d’une base vierge et tester la réponse après l’échec du premier pull, puis après une première publication réussie avec un résultat vide si ce cas est valide.
2. **Vocabulaire.** Utiliser les termes du domaine dans le code, les tests et les tickets. Le NID reste interne à DATA FAN. L’`uid` est la seule clé de personne exposée aux consommateurs autorisés. [Glossaire](GLOSSARY.md)
3. **Transformation.** Avant de modifier la sélection des extraits ou la traçabilité, vérifier les décisions sur le rejet de run et la version des mappings. Pour vérifier le nombre exact de liens d’entrée, comparer toutes les lignes avant de les regrouper par source. En revue, vérifier que l’assertion échoue aussi pour un lien supplémentaire de la même source. [ADR 0001 sur les extraits du jour](docs/adr/0001-pas-de-repli-sur-fichier-precedent.md) · [ADR 0002 sur le lineage des mappings](docs/adr/0002-version-des-mappings-dans-le-lineage.md)
4. **Agents.** Consulter les instructions du dépôt pour le suivi des tickets, les labels de triage et la lecture de la documentation du domaine. [AGENTS.md](AGENTS.md)
