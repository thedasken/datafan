# 01 : Ingestion LDAP et RH en Snapshot brut immuable

**What to build :** À partir d'un extrait LDAP et d'un extrait RH fournis manuellement (hors production), l'opérateur lance une ingestion et obtient un Snapshot brut par source, copie complète et immuable des données reçues, identifié par sa source et sa date d'ingestion. Un Snapshot brut écrit n'est plus jamais modifié. Ce ticket pose aussi la convention de tests du projet (le dépôt n'en contient aucun) : les premiers tests sont écrits sur ce comportement observable depuis l'extérieur.

**Blocked by :** None (can start immediately)

**Status:** ready-for-agent

- [ ] Une ingestion à partir d'un extrait LDAP et d'un extrait RH produit un Snapshot brut distinct pour chaque source
- [ ] Chaque Snapshot brut porte sa source et sa date d'ingestion
- [ ] Le contenu d'un Snapshot brut est identique au contenu de l'extrait reçu
- [ ] Un Snapshot brut déjà écrit ne peut pas être modifié par une nouvelle ingestion
- [ ] Une convention de tests est établie et au moins un test de ce comportement est exécutable
