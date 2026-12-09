MVP : prouver la faisabilité. Pas de robustesse de production avant le ticket 09.

Status: ready-for-agent

# Spec : Consolidation MDM des personnes et livraison de Data Products

## Problem Statement

Les données de référence concernant les personnes sont dispersées entre plusieurs systèmes sources faisant autorité : LDAP et RH. Chaque application métier qui a besoin de ces données les récupère séparément, avec des règles et des doublons propres, et sans garantie de cohérence entre elles.

Il n'existe pas aujourd'hui de référence consolidée des personnes, ni de moyen contrôlé pour une application métier d'obtenir une copie cohérente et versionnée de ces données. Une personne qui doit télécharger ces données pour une application n'a aucun moyen de savoir quelle version elle obtient, ni de garantir qu'elle est issue de sources réconciliées.

## Solution

DATA FAN consolide les données des personnes issues de LDAP et RH en un Golden Record par personne réelle, à partir d'un identifiant commun. Chaque consolidation produit une nouvelle version du Data Product « annuaire des personnes », que l'Application cliente (affichée comme DATA FAN) met à disposition des personnes autorisées sous forme de Livraisons complètes.

Pour l'utilisateur :
- Les personnes qui ont un droit sur le Data Product peuvent télécharger une Livraison complète, et savent exactement quelle version elles obtiennent.
- Les administrateurs DATA FAN gèrent les comptes et les droits.
- Les équipes source corrigent les données dans leur système, pas dans DATA FAN ; les enregistrements qui ne peuvent pas être rapprochés leur sont signalés.

Hors production, les sources sont remplacées par des extraits fournis manuellement, qui suivent le même chemin de traitement que la production.

## User Stories

### Ingestion et stockage brut

1. En tant qu'opérateur, je veux que l'ingestion LDAP et RH s'exécute chaque jour en production, afin que les données soient à jour sans intervention.
2. En tant qu'opérateur, je veux pouvoir déclencher une ingestion à la demande, afin de rejouer un traitement après une correction.
3. En tant qu'opérateur hors production, je veux fournir un extrait LDAP et un extrait RH comme source de remplacement, afin de tester le traitement sans accès à l'intranet.
4. En tant qu'opérateur, je veux que chaque ingestion produise une copie complète de la source, afin de pouvoir rejouer une consolidation passée.
5. En tant qu'opérateur, je veux que chaque Snapshot brut soit identifié par sa date et sa source, afin de savoir d'où vient chaque donnée.
6. En tant qu'opérateur, je veux qu'une ingestion ultérieure préserve le contenu et la provenance des Snapshots bruts déjà écrits, afin de garantir la traçabilité.

### Rapprochement et Golden Records

7. En tant qu'équipe de données, je veux qu'une personne présente dans LDAP et RH soit représentée par un seul Golden Record, afin de ne pas avoir de doublons.
8. En tant qu'équipe de données, je veux que le rapprochement se fasse sur un identifiant commun aux deux sources, afin que l'association soit fiable.
9. En tant qu'équipe de données, je veux qu'un enregistrement sans identifiant commun ne produise pas de Golden Record automatiquement, afin de ne jamais associer une donnée à la mauvaise personne.
10. En tant qu'équipe source, je veux voir la liste des enregistrements non rapprochés, afin de corriger la donnée dans mon système source.
11. En tant qu'équipe de données, je veux que le Golden Record de la personne contienne le socle d'attributs : nom, prénom, adresse e-mail, service et statut d'activité.
12. En tant qu'équipe de données, je veux que, pour un attribut présent dans les deux sources avec des valeurs différentes, la valeur RH soit retenue, afin d'appliquer une règle de survie claire.
13. En tant qu'équipe de données, je veux que le statut d'activité soit toujours celui de la source RH, afin qu'une personne désactivée côté RH ne reste pas active.
14. En tant qu'équipe de données, je veux que chaque valeur d'un Golden Record puisse être remontée jusqu'au Snapshot brut et à l'enregistrement source d'origine, afin de pouvoir expliquer chaque donnée.
15. En tant qu'équipe de données, je veux qu'une personne qui disparaît d'une source soit archivée et non supprimée, afin de conserver l'historique.
16. En tant qu'équipe de données, je veux que l'historique des changements d'un Golden Record soit conservé, afin de savoir ce qu'il valait à une date donnée.
17. En tant qu'équipe de données, je ne veux pas pouvoir modifier un Golden Record directement dans DATA FAN, afin que les sources restent la seule référence de correction.

### Contrôles qualité et versions

18. En tant qu'équipe de données, je veux que la consolidation vérifie que l'identifiant commun est présent et unique dans chaque source, afin de détecter les anomalies d'identifiants.
19. En tant qu'équipe de données, je veux que la consolidation vérifie que le nom et le prénom ne sont pas vides, afin d'éviter des personnes sans identité.
20. En tant qu'équipe de données, je veux que la consolidation vérifie que l'adresse e-mail a un format valide, afin de ne pas livrer d'adresse inutilisable.
21. En tant qu'équipe de données, je veux qu'un contrôle qualité en échec empêche la publication d'une nouvelle version, afin de ne jamais livrer de données non conformes.
22. En tant qu'équipe de données, je veux que la version précédente du Data Product reste disponible si une consolidation échoue, afin que les applications ne perdent pas leurs données.
23. En tant qu'équipe de données, je veux qu'une consolidation réussie crée une nouvelle version du Data Product « annuaire des personnes », afin que chaque version corresponde à un état consolidé identifiable.
24. En tant qu'équipe de données, je veux que la consolidation se lance après chaque ingestion réussie, afin qu'une version corresponde à un Snapshot brut.

### Data Product et Livraisons

25. En tant que personne autorisée, je veux voir les Data Products pour lesquels j'ai un droit, afin de savoir ce que je peux télécharger.
26. En tant que personne autorisée, je veux télécharger une Livraison complète d'un Data Product, afin d'alimenter mon application métier.
27. En tant que personne autorisée, je veux savoir quelle version du Data Product ma Livraison contient, afin de savoir à quelle date elle correspond.
28. En tant que personne autorisée, je veux que ma Livraison contienne l'ensemble du socle d'attributs, afin que l'application pilote dispose de toutes les données nécessaires.
29. En tant qu'utilisateur de l'application pilote, je veux accéder à l'annuaire des personnes consolidé, afin de remplacer mes sources éparpillées par une référence unique.

### Authentification et droits

30. En tant que personne, je veux me connecter à l'Application cliente avec un compte propre à DATA FAN, afin d'accéder à mes données.
31. En tant qu'administrateur DATA FAN, je veux créer les comptes des utilisateurs, afin qu'aucune personne ne puisse s'inscrire seule.
32. En tant qu'administrateur DATA FAN, je veux accorder un droit explicite sur un Data Product à une personne, afin de contrôler qui télécharge quoi.
33. En tant qu'administrateur DATA FAN, je veux retirer un droit et voir ce retrait prendre effet immédiatement, afin de révoquer un accès sans délai.
34. En tant que personne non autorisée sur un Data Product, je ne dois pas pouvoir télécharger de Livraison de ce Data Product, afin de respecter les droits.
35. En tant qu'administrateur DATA FAN, je veux désactiver un compte sans le supprimer, afin de bloquer l'accès d'une personne qui quitte l'organisation tout en conservant l'historique.
36. En tant qu'administrateur DATA FAN, je veux réactiver un compte désactivé, afin de rétablir l'accès sans refaire l'attribution des droits.
37. En tant qu'administrateur DATA FAN, je veux réinitialiser le mot de passe d'un utilisateur, afin de lui redonner accès après un oubli.
38. En tant qu'administrateur DATA FAN, je veux consulter la liste des comptes et rechercher un compte, afin de retrouver rapidement une personne.
39. En tant qu'administrateur DATA FAN, je veux consulter le journal des actions d'administration, afin de savoir qui a créé, modifié ou retiré un accès et quand.
40. En tant que personne, je veux devoir changer mon mot de passe temporaire à ma première connexion, afin que seul moi connaisse mon mot de passe.
41. En tant que personne, je veux que ma session expire après une période d'inactivité, afin de protéger mon accès sur un poste partagé.

## Implementation Decisions

### Architecture constraints

The implementation must comply with `docs/ARCHITECTURE.md`.

- Bronze: SeaweedFS through its S3-compatible API.
- Silver: PostgreSQL.
- Operational Gold: PostgreSQL.

Use the infrastructure defined in `compose.yml`.

### Modules et seams

- **Module de consolidation** (seam 1) : point d'entrée unique qui reçoit des Snapshots bruts et produit soit une nouvelle version du Data Product, soit un échec qui laisse la version précédente disponible. Il porte le rapprochement, la règle de survie, l'archivage, les contrôles qualité et le lineage.
- **Module d'accès aux Livraisons** (seam 2) : interface HTTP authentifiée, consommée par l'interface web de l'Application cliente, qui liste les Data Products accessibles à une personne et fournit une Livraison d'une version donnée. Il vérifie le droit explicite avant toute livraison. Les opérations d'administration (comptes, droits, journal) passent par la même interface HTTP authentifiée, avec un contrôle de rôle administrateur.
- Ces deux modules sont les seuls seams ; l'ingestion et le stockage sont des étapes internes du pipeline, déclenchées par un ordonnanceur.

### Règles de consolidation

- Le rapprochement se fait uniquement sur un identifiant commun aux sources LDAP et RH.
- Un enregistrement sans identifiant commun est marqué « non rapproché » ; il ne produit pas de Golden Record.
- Règle de survie par défaut : la valeur RH prime en cas de conflit. Le statut d'activité suit toujours la source RH.
- Une personne absente d'une source est archivée (inactive) ; elle n'est jamais supprimée.
- L'historique des Golden Records est conservé.
- Chaque valeur consolidée garde son lien vers le Snapshot brut et l'enregistrement source d'origine.
- Une consolidation produit une version du Data Product si et seulement si tous les contrôles qualité passent.
- Les trois contrôles bloquants sont : identifiant commun présent et unique par source, nom et prénom non vides, adresse e-mail au format valide.

### Modèle de données et versions

- Un Snapshot brut est une copie complète, identifiée par la source et la date d'ingestion. Le MVP préserve le contenu et ces métadonnées lors des ingestions ultérieures. En cas de collision de clé S3, l'ingestion échoue et le Snapshot brut existant reste accessible à la même référence. [ADR 0003](../../docs/adr/0003-immutabilite-applicative-snapshots-bruts.md)
- Une version du Data Product correspond à une consolidation réussie ; chaque Livraison référence une version précise.
- Le Data Product « annuaire des personnes » expose l'ensemble du socle d'attributs.
- Seule la couche Gold opérationnelle est construite en première version ; la couche analytique est hors périmètre.

### Authentification et droits

- Authentification propre à l'Application cliente (ADR 0001) ; LDAP n'est pas utilisé pour l'authentification tant qu'il n'est pas accessible depuis l'environnement concerné.
- Les comptes sont créés par un Administrateur DATA FAN ; il n'existe pas d'auto-inscription.
- Un compte est indépendant d'une Personne du Golden Record : il n'existe pas de liaison obligatoire. Son identifiant de connexion est l'adresse e-mail, unique dans le système ; une adresse déjà utilisée est refusée.
- Le premier Administrateur DATA FAN est créé par une commande d'opérateur, hors interface web. Les administrateurs suivants sont créés depuis l'interface par un administrateur existant.
- Le rôle administrateur est séparé du droit de téléchargement : un administrateur n'a aucun accès implicite aux Data Products.
- Un administrateur ne peut pas désactiver son propre compte ; le système refuse de désactiver le dernier administrateur actif.
- Mot de passe : l'administrateur fixe un mot de passe initial temporaire, changé obligatoirement à la première connexion. Tant qu'il ne l'est pas, la personne peut seulement changer son mot de passe. Un administrateur peut réinitialiser le mot de passe avec le même mode temporaire. Politique : 12 caractères minimum, sans règle de composition ni de renouvellement.
- 5 échecs de connexion consécutifs entraînent un blocage temporaire de 15 minutes. Une session expire après 30 minutes d'inactivité.
- Un droit est accordé explicitement, par Data Product, à une personne authentifiée. Un droit ne peut être accordé que sur un Data Product ayant au moins une version publiée. L'attribution se fait un droit à la fois. Un droit donne accès à toutes les versions du Data Product.
- Son retrait prend effet immédiatement : les droits et l'état du compte sont vérifiés à chaque requête côté serveur, sans attendre l'expiration de la session.
- Désactivation : un compte se désactive sans être supprimé, et bloque l'accès dès la requête suivante. La désactivation conserve les droits ; la réactivation rétablit l'accès sans nouvelle attribution.
- Administration : quatre écrans dans l'interface web, réservés aux administrateurs : liste des comptes avec recherche, création de compte, gestion des droits par compte, consultation du journal.
- Journal des actions d'administration : chaque entrée contient le type d'action, l'administrateur, la cible (compte ou couple personne / Data Product) et la date et l'heure, sans valeur de mot de passe. Le journal est en lecture seule, consulté par les administrateurs uniquement ; aucune entrée ne peut être modifiée ni supprimée.

### Ordonnancement et environnements

- Production : ingestion quotidienne, consolidation après chaque ingestion réussie, déclenchement manuel possible pour un rejeu.
- Hors production : ingestion à la demande à partir d'extraits LDAP et RH fournis manuellement, qui suivent le même chemin de traitement.

### Contrats

- Le module de consolidation expose un résultat qui indique soit la nouvelle version publiée, soit l'échec avec la liste des contrôles en échec, et la liste des enregistrements non rapprochés.
- Le module d'accès expose la liste des Data Products accessibles à la personne et le téléchargement d'une Livraison par version.

## Testing Decisions

- **Ce qui fait un bon test** : tester le comportement observable depuis l'extérieur d'un seam (résultat de consolidation, version publiée, droits d'accès, contenu d'une Livraison), jamais les détails internes (ordre des appels, structure des tables).
- **Modules testés** :
  - Module de consolidation, avec des extraits LDAP et RH en entrée. Cas à couvrir : rapprochement nominal, enregistrement non rapproché, conflit résolu par la règle RH, personne absente archivée, chacun des trois contrôles bloquants, version précédente conservée en cas d'échec, lineage présent sur chaque valeur.
  - Module d'accès aux Livraisons : cas autorisé, cas non autorisé, retrait de droit effectif immédiatement, version demandée correspondant à la Livraison.
  - Administration (seam 2) : création de compte et unicité de l'e-mail, premier mot de passe temporaire changé obligatoirement, blocage après 5 échecs, expiration de session, droit refusé sur un Data Product sans version publiée, désactivation et réactivation sans perte de droits, refus de désactiver son propre compte ou le dernier administrateur, journal présent pour chaque action d'administration.
- **Données de test** : les extraits LDAP et RH servent de jeux de données ; ils suivent le même format que la production.
- **Prior art** : aucun test n'existe dans le dépôt, le backend étant un squelette FastAPI avec un seul endpoint. Les premiers tests établissent la convention.

### Infrastructure verification

Behavioral tests must also verify mandatory infrastructure integrations.

Use real infrastructure services for integration tests when persistence is part of the acceptance criteria.

Mocks and in-memory implementations alone are not sufficient to validate these requirements.

## Out of Scope

- Couche Gold analytique (faits, dimensions, KPI).
- Entités autres que les personnes.
- Édition manuelle des Golden Records dans DATA FAN.
- Authentification par LDAP et tout fournisseur d'identité externe.
- Auto-inscription des utilisateurs.
- Règles de survie par attribut autres que la règle RH par défaut.
- Nom final de l'application pilote (désigné « application pilote » en attendant).
- Connexion directe aux sources hors production.
- Immutabilité imposée par le stockage Bronze. Voir le [ticket 12](issues/12-immutabilite-stockage-bronze.md).

## Further Notes

- Glossaire de référence : `GLOSSARY.md` à la racine. Les termes employés ici en sont issus.
- ADR liées : `docs/adr/0001-authentification-propre-application.md` (authentification propre, LDAP écarté avant la production) et `docs/adr/0002-pas-d-edition-manuelle-golden-records.md` (pas d'édition manuelle des Golden Records).
- Le nom interne de l'application est Data Product Client App ; son nom affiché est DATA FAN.
