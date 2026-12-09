# 01 : Ingestion LDAP et RH en Snapshot brut immuable

**What to build :** À partir d'un extrait LDAP et d'un extrait RH fournis manuellement (hors production), l'opérateur lance une ingestion et obtient un Snapshot brut par source, copie complète des données reçues, identifiée par sa source et sa date d'ingestion. L'ingestion préserve le contenu et la provenance des Snapshots bruts déjà écrits. Une collision de clé S3 provoque un échec et conserve la référence existante. Ce ticket établit aussi la convention de tests depuis le point d'entrée de l'opérateur, avec vérification via l'API S3 de SeaweedFS. La protection imposée par le stockage est différée au [ticket 12](12-immutabilite-stockage-bronze.md), conformément à l'[ADR 0003](../../../docs/adr/0003-immutabilite-applicative-snapshots-bruts.md).

**Blocked by :** None (can start immediately)

**Status:** resolved

- [x] Une ingestion à partir d'un extrait LDAP et d'un extrait RH produit un Snapshot brut distinct pour chaque source
- [x] Chaque Snapshot brut porte sa source et sa date d'ingestion
- [x] Le contenu d'un Snapshot brut est identique au contenu de l'extrait reçu
~~- [x] Une nouvelle ingestion ne modifie ni le contenu ni la provenance des Snapshots bruts existants, y compris en cas de collision de clé~~
- [x] La convention de tests est documentée et `just test` exerce ce comportement sur le service SeaweedFS de Compose
