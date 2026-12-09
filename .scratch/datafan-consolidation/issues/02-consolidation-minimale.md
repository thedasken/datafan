# 02 : Consolidation minimale de bout en bout

**What to build :** À partir des Snapshots bruts LDAP et RH, la consolidation rapproche les enregistrements qui partagent l'identifiant commun et produit un Golden Record par personne réelle, portant le socle d'attributs (nom, prénom, adresse e-mail, service, statut d'activité). Une consolidation réussie publie une nouvelle version du Data Product « annuaire des personnes ». Les contrôles qualité et la règle de survie complète viennent dans les tickets suivants.

**Blocked by :**
- 01 : Ingestion LDAP et RH en Snapshot brut immuable

**Status:** ready-for-agent

- [ ] Deux enregistrements LDAP et RH partageant l'identifiant commun donnent un seul Golden Record
- [ ] Le Golden Record contient nom, prénom, adresse e-mail, service et statut d'activité
- [ ] Une consolidation réussie publie une nouvelle version identifiable du Data Product « annuaire des personnes »
- [ ] Le résultat de la consolidation indique la version publiée
