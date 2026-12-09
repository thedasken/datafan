# Immutabilité des Snapshots bruts au niveau applicatif pour le MVP

Le MVP garantit qu'une ingestion DATA FAN ne peut écraser ni le contenu ni la provenance (source et date d'ingestion) d'un Snapshot brut déjà écrit dans Bronze. La commande utilise une création conditionnelle S3 (`If-None-Match: *`) et signale toute collision comme un échec. Cette garantie couvre les rejeux et les écritures concurrentes à la même clé, avec des références historiques `s3://bucket/key` stables lors des ingestions.

Cette protection suffit pour le MVP et conserve SeaweedFS 4.54 ainsi que les références existantes. Sur le service utilisé, la politique de bucket testée pour exiger l'en-tête conditionnel a également rejeté une création qui le fournissait. Le versionnement seul préserve les versions antérieures, mais une référence sans identifiant de version suit la version courante.

## Conséquences

Un accès direct au stockage avec des droits suffisants, y compris via les identifiants S3 utilisés hors de la commande d'ingestion, peut remplacer ou supprimer un objet. Un remplacement peut aussi altérer sa provenance. Le MVP accepte ce risque pour les opérations hors du chemin d'ingestion. La protection imposée par le stockage est différée au [ticket 12](../../.scratch/datafan-consolidation/issues/12-immutabilite-stockage-bronze.md).
