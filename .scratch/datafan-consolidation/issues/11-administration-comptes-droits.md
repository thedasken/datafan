# 11 : Administration des comptes et des droits

**Labels:** post-mvp

**What to build :** Un administrateur DATA FAN gère les comptes et les droits depuis quatre écrans de l'interface web, réservés aux administrateurs : liste des comptes avec recherche, création de compte, gestion des droits par compte, et consultation du journal. Le premier administrateur est créé par une commande d'opérateur hors interface web ; les suivants sont créés depuis l'interface. Un administrateur fixe un mot de passe initial temporaire, peut réinitialiser un mot de passe, désactiver et réactiver un compte, et accorder ou retirer un droit un par un, uniquement sur un Data Product ayant au moins une version publiée. La désactivation conserve les droits. Un administrateur ne peut pas désactiver son propre compte, et le système refuse de désactiver le dernier administrateur actif. Chaque action d'administration est journalisée (type d'action, administrateur, cible, date et heure, sans mot de passe) dans un journal en lecture seule.

**Blocked by :**
- 08 : Connexion, mot de passe et vérification des droits
- 02 : Consolidation minimale de bout en bout

**Status:** ready-for-agent

- [ ] Une commande d'opérateur crée le premier administrateur ; les suivants sont créés depuis l'interface par un administrateur
- [ ] Le rôle administrateur n'accorde aucun droit de téléchargement implicite
- [ ] La création de compte refuse une adresse e-mail déjà utilisée
- [ ] Un compte peut être créé avec un mot de passe initial temporaire
- [ ] La liste des comptes se consulte et se filtre par recherche
- [ ] Un administrateur peut réinitialiser le mot de passe d'un utilisateur, avec le même mode temporaire
- [ ] Un compte se désactive sans être supprimé, et se réactive sans nouvelle attribution de droits
- [ ] Un droit s'accorde ou se retire un par un, sur un Data Product ayant au moins une version publiée
- [ ] L'attribution d'un droit sur un Data Product sans version publiée est refusée
- [ ] Un administrateur ne peut pas désactiver son propre compte
- [ ] Le système refuse de désactiver le dernier administrateur actif
- [ ] Chaque action d'administration apparaît dans le journal avec son type, son auteur, sa cible et sa date-heure, sans valeur de mot de passe
- [ ] Le journal est consultable par les administrateurs uniquement et ne permet ni modification ni suppression
