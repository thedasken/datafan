# 03 : Contrôles qualité bloquants

**Labels:** post-mvp

**What to build :** Avant toute publication, la consolidation vérifie trois contrôles bloquants : l'identifiant commun est présent et unique dans chaque source, le nom et le prénom ne sont pas vides, et l'adresse e-mail a un format valide. Si un contrôle échoue, aucune nouvelle version n'est publiée, la version précédente reste disponible, et le résultat liste les contrôles en échec.

**Blocked by :**
- 02 : Consolidation minimale de bout en bout

**Status:** ready-for-agent

- [ ] Un identifiant commun absent ou dupliqué dans une source fait échouer la consolidation
- [ ] Un nom ou un prénom vide fait échouer la consolidation
- [ ] Une adresse e-mail au format invalide fait échouer la consolidation
- [ ] En cas d'échec, aucune nouvelle version n'est publiée et la version précédente reste disponible
- [ ] En cas d'échec, le résultat liste les contrôles en échec
- [ ] Si tous les contrôles passent, une version est publiée
