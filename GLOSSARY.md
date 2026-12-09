# DATA FAN

Plateforme de Master Data Management (MDM) qui consolide les données de systèmes faisant autorité et les distribue sous forme de Data Products aux applications métier.

## Langage

### Sources et couches

**Système source** :
Système d'information externe qui fait autorité sur une donnée. DATA FAN le consulte sans jamais le modifier.
_À éviter_ : système externe, IS

**Bronze** :
Couche des données brutes issues des systèmes sources, conservées sans transformation.
_À éviter_ : raw, landing

**Silver** :
Couche des données normalisées et des Golden Records.
_À éviter_ : staging

**Gold** :
Couche des Data Products, dérivés des Golden Records.

### Données de référence et livraison

**Golden Record** :
Représentation consolidée et indépendante des applications d'une entité du monde réel, construite à partir des données normalisées des systèmes sources. Un Golden Record n'est pas un enregistrement source : plusieurs enregistrements sources qui désignent la même entité se rejoignent en un seul Golden Record.
_À éviter_ : master record, enregistrement maître

**Rapprochement** :
Opération qui associe des enregistrements sources désignant la même entité, à partir d'un identifiant commun, pour produire un Golden Record.
_À éviter_ : matching (en français), dédoublonnage

**Règle de survie** :
Règle qui détermine, pour un attribut dont plusieurs systèmes sources donnent des valeurs, laquelle devient la valeur du Golden Record. Par défaut, la source RH prime en cas de conflit.
_À éviter_ : survivorship (en français), priorité

**Administrateur DATA FAN** :
Personne habilitée à créer les comptes de l'Application cliente et à accorder ou retirer les droits sur les Data Products.
_À éviter_ : admin, gestionnaire

**Enregistrement non rapproché** :
Enregistrement source qui n'a pas d'identifiant commun avec l'autre source. Il ne produit pas de Golden Record et est signalé pour correction dans la source.
_À éviter_ : doublon, orphelin

**Personne** :
Type d'entité du périmètre de la première version, alimentée par les systèmes LDAP et RH.

**Application pilote** :
Application métier qui consomme le Data Product annuaire des personnes lors de la première version.

**Data Product** :
Projection orientée consommateur d'un ensemble de Golden Records, destinée à une application métier ou à l'analyse. Chaque consolidation des Golden Records crée une nouvelle version du Data Product.
_À éviter_ : vue, extraction

**Snapshot brut** :
Copie complète des données telles que reçues d'un **Système source** lors d'une ingestion, stockée dans la couche **Bronze**. Pour le MVP, DATA FAN garantit que les ingestions ultérieures préservent son contenu et sa provenance (source et date d'ingestion). [ADR 0003](docs/adr/0003-immutabilite-applicative-snapshots-bruts.md)
_À éviter_ : snapshot (seul, sans qualificatif)

**Application cliente** :
Application web qui permet à une personne authentifiée de sélectionner et télécharger des Livraisons de Data Products pour lesquels elle a un droit. Nom interne : Data Product Client App ; nom affiché à l'utilisateur : DATA FAN.
_À éviter_ : portail, interface

**Livraison de Data Product** :
Snapshot complet d'un Data Product, téléchargé par une personne authentifiée depuis l'application web pour alimenter une application métier. Chaque Livraison référence une version précise du Data Product.
_À éviter_ : snapshot (seul, sans qualificatif), export, téléchargement
