# DATA FAN

Plateforme souveraine qui centralise, harmonise et expose en lecture seule les référentiels et les données de profil des personnels, à partir de sources internes.

## Personnes et identifiants

**NID**:
Identifiant interne d'une personne, commun aux militaires et aux civils. Il ne sort jamais de DATA FAN.
_Éviter_ : matricule

**uid**:
Identifiant du compte LDAP nominatif d'une personne (de la forme `p.nom`), en relation 1:1 avec le NID. C'est la seule clé de personne exposée aux consommateurs.
_Éviter_ : identifiant LDAP, compte nominatif, login

**Adresse fonctionnelle**:
Entrée LDAP sans NID, qui ne désigne pas une personne.

## Sources et fichiers

**Source**:
Système qui publie un extrait complet de ses données : SI RH, Gouv, LDAP, PAr.

**Extrait**:
État complet d'une source à un instant donné, déposé tel quel dans le bronze. Il n'y a jamais de delta.
_Éviter_ : export partiel, delta

**Mapping**:
Correspondance entre un code propre à une source et le code harmonisé d'un référentiel (grade, unité). Les mappings sont versionnés.

## Runs et rejets

**Run silver**:
Reconstruction du silver à partir du fichier de chaque source à la date du pull et d'une version des mappings.

**Run gold**:
Reconstruction des tables gold à partir du silver, à la date de référence.

**Pull**:
Récupération quotidienne de l'extrait de chaque source, même si son contenu n'a pas changé depuis la veille.

**Date de référence**:
Date du pull dont sont issus les fichiers d'un run. C'est elle qui détermine l'état courant.

**Fraîcheur**:
Date de la dernière mise à jour réussie de la plateforme, que le contenu ait changé ou non. Elle ne correspond pas à la date de publication des sources.

**Rejet de run**:
Abandon d'un run silver entier, causé par un fichier invalide, une incohérence entre sources ou une source manquante à la date du pull. Aucune source n'est mise à jour.

## Exposition

**Consommateur**:
Application métier qui lit DATA FAN en lecture seule, avec ses propres droits.
_Éviter_ : client (réservé à la partie technique HTTP)

**Rôle applicatif**:
Ensemble de droits attribué à un consommateur : les endpoints qu'il peut appeler et sa projection. Il ne concerne jamais un utilisateur final.

**Référentiel**:
Table gold sans donnée de personne (grades, unités).

**Projection**:
Sous-ensemble des colonnes de la table des personnels auquel un consommateur a droit.

**État courant**:
Ce qui est vrai à la date de référence, d'après les dates de début et de fin fournies par les sources.
