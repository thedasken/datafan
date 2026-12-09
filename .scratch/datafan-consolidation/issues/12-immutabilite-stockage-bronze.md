# 12 : Immutabilité des Snapshots bruts imposée par le stockage Bronze

**Labels:** post-mvp

**What to build :** Après le MVP, choisir et faire approuver une protection côté stockage qui s'applique aussi aux appels S3 directs effectués avec les identifiants d'ingestion. L'[ADR 0003](../../../docs/adr/0003-immutabilite-applicative-snapshots-bruts.md) décrit les limites constatées avec SeaweedFS 4.54. Évaluer les options et leurs effets sur les références historiques avant toute modification d'infrastructure ou des références.

**Blocked by :**
- 01 : Ingestion LDAP et RH en Snapshot brut immuable (résolu)

**Status:** needs-triage

- [ ] Les identifiants d'ingestion permettent de créer un Snapshot brut à une nouvelle clé
- [ ] Le service S3 refuse aux identifiants d'ingestion le remplacement et la suppression d'un Snapshot brut existant ainsi que l'altération de sa provenance
- [ ] Les références historiques continuent de donner accès au contenu et à la provenance d'origine. Si le format doit évoluer, la décision inclut une migration approuvée et vérifiée des références existantes
- [ ] Des tests d'intégration démontrent ces garanties avec le service de stockage retenu et les identifiants d'ingestion
