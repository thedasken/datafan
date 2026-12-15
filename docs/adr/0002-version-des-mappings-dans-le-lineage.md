# Version des mappings dans le lineage

Les mappings d'harmonisation (codes grade et unité propres à chaque source → code harmonisé) sont des fichiers versionnés dans le dépôt. Chaque run silver enregistre la version utilisée dans `transform_runs.mapping_version`. Sans cette information, deux runs sur les mêmes fichiers bronze (par exemple avant et après l'ajout d'un mapping manquant) donneraient des silvers différents, et le lineage `transform_run_inputs` → fichiers ne permettrait pas d'expliquer pourquoi.

## Options écartées

- **Mappings dans une table Postgres éditée à la main** : pas d'historique ni de revue, et la version d'un run n'est pas reconstructible.
- **Lineage limité aux fichiers d'entrée** : il ne suffit pas, puisque le résultat d'un run dépend aussi des mappings.
