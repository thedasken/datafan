# Pas de repli sur un fichier précédent

Le TL silver prend toujours le fichier de chaque source à la date du pull. Si un seul de ces fichiers est invalide ou manquant, tout le run est rejeté : le silver, le gold et `exploit` restent inchangés, y compris pour les sources dont le fichier est valide. La source fautive doit être corrigée. Nous refusons de nous rabattre sur un fichier plus ancien : le silver combinerait alors des sources d'états différents (l'une du 15, l'autre resté au 14), alors que `exploit` porterait une seule date de mise à jour.

## Options écartées

- **Repli, dans le même run, sur le dernier fichier valide de la source fautive** : une source valide n'aurait plus été bloquée par une autre, mais au prix de cet état mixte et d'une logique de sélection plus complexe.

## Conséquences

- Une source fautive bloque la mise à jour de toutes les autres jusqu'à sa correction. Ce retard se voit dans `exploit.last_updated_at` et dans les runs en statut `rejected`.
