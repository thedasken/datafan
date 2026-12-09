# 07 : Ordonnancement et environnements

**Labels:** post-mvp

**What to build :** En production, l'ingestion LDAP et RH se lance chaque jour, et une consolidation se lance après chaque ingestion réussie. L'opérateur peut déclencher un rejeu à la demande. Hors production, l'ingestion se fait à partir d'extraits fournis manuellement, en suivant le même chemin de traitement que la production.

**Blocked by :**
- 01 : Ingestion LDAP et RH en Snapshot brut immuable
- 03 : Contrôles qualité bloquants

**Status:** ready-for-agent

- [ ] L'ingestion quotidienne se déclenche en production sans intervention
- [ ] Une consolidation se lance après chaque ingestion réussie
- [ ] Une ingestion déclenchée à la demande rejoue le traitement complet
- [ ] Une ingestion hors production à partir d'extraits suit le même chemin de traitement que la production
- [ ] Une ingestion échouée ne déclenche pas de consolidation
