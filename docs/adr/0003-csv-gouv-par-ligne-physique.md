# Un enregistrement Gouv par ligne physique

## Contexte

Le MVP utilise des extraits Gouv simulés. La récupération après une erreur CSV multiligne devait deviner si les lignes consommées étaient des enregistrements ou du texte de libellé. Cette ambiguïté faisait tantôt apparaître une absence injustifiée, tantôt disparaître une absence établie dans le rapport de rejet.

## Décision

Le CSV Gouv du MVP contient un enregistrement par ligne physique non vide. Les retours à la ligne dans les champs sont interdits. Les champs entre guillemets conservent les conventions CSV pour les virgules et les guillemets doublés. Après un en-tête valide, chaque ligne est validée indépendamment et les lignes vides sont ignorées. Un couple type/code lisible sur une ligne invalide compte pour le diagnostic des références SI RH. Une référence mappée sans déclaration identifiable du type attendu dans Gouv donne lieu à un rejet intersources. Cette décision s’applique uniquement à Gouv.

## Conséquences

Le rapport situe l’erreur sur la ligne physique et peut aussi signaler les erreurs des lignes suivantes. Un ancien extrait Gouv dont les champs contiennent des retours à la ligne doit être régénéré pour être accepté au rejeu. Le bronze conserve les octets reçus. Le rejet du run conserve la dernière publication et ses garanties de traçabilité, conformément aux ADR 0001 et 0002.
