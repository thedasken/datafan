# Pas de repli sur un fichier précédent

Le TL silver utilise les extraits fournis pour le pull courant. L’EL transmet la ligne d’ingestion correspondant à chaque extrait. Quand le triplet source, date du pull et hash correspond à une ingestion réussie, l’EL réutilise cette ligne et l’objet bronze existant. Le lineage enregistre les lignes utilisées par ce run.

Si Gouv fournit A, puis B, puis A le même jour, le troisième pull traite A et pointe vers sa ligne d’ingestion d’origine. Ce résultat vaut aussi lorsque B est invalide.

Si un extrait du pull courant est invalide ou manquant, le rejet du run conserve l’état du silver, du gold et d’`exploit` pour toutes les sources. Un repli risquerait de combiner des états de sources différents sous une même date de mise à jour.

## Options écartées

- **Repli, dans le même run, sur le dernier fichier valide de la source fautive** : une source valide n'aurait plus été bloquée par une autre, mais au prix de cet état mixte et d'une logique de sélection plus complexe.

## Conséquences

- Une source fautive bloque la mise à jour de toutes les autres jusqu'à sa correction. Ce retard se voit dans `exploit.last_updated_at` et dans les runs en statut `rejected`.
