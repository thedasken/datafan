# 05 : Règle de survie RH et lineage

**Labels:** post-mvp

**What to build :** Quand LDAP et RH donnent des valeurs différentes pour un même attribut, la valeur RH devient la valeur du Golden Record. Le statut d'activité suit toujours la source RH. Chaque valeur d'un Golden Record reste reliée au Snapshot brut et à l'enregistrement source d'origine, pour pouvoir expliquer chaque donnée.

**Blocked by :**
- 02 : Consolidation minimale de bout en bout

**Status:** ready-for-agent

- [ ] Pour un attribut présent dans les deux sources avec des valeurs différentes, la valeur RH est retenue
- [ ] Le statut d'activité est celui de la source RH, même si LDAP indique autre chose
- [ ] Chaque valeur d'un Golden Record permet de remonter à son Snapshot brut et à son enregistrement source
