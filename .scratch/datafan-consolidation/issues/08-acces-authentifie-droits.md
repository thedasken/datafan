# 08 : Connexion, mot de passe et vérification des droits

**What to build :** Une personne se connecte à l'interface web de l'Application cliente avec un compte propre à DATA FAN, identifié par son adresse e-mail. Son mot de passe temporaire doit être changé à la première connexion, et tant qu'il ne l'est pas, elle ne peut rien faire d'autre que le changer. Les échecs répétés bloquent temporairement la connexion, et la session expire après 30 minutes d'inactivité. Chaque requête vérifie côté serveur le droit sur le Data Product et l'état du compte : un droit retiré ou un compte désactivé est refusé dès la requête suivante, sans attendre l'expiration de la session. Les comptes sont créés par le ticket 11 ; ce ticket les utilise. L'API est authentifiée et consommée par l'interface web.

**Blocked by :**
- 02 : Consolidation minimale de bout en bout

**Status:** ready-for-agent

- [ ] Une personne se connecte à l'interface web avec son adresse e-mail et son mot de passe
- [ ] Il n'existe aucun moyen de s'inscrire soi-même
- [ ] Un mot de passe temporaire doit être changé à la première connexion ; tant qu'il ne l'est pas, seul le changement de mot de passe est accessible
- [ ] La politique de mot de passe est appliquée : 12 caractères minimum
- [ ] 5 échecs de connexion consécutifs bloquent la connexion pendant 15 minutes
- [ ] Une session expire après 30 minutes d'inactivité
- [ ] Un droit accordé sur un Data Product est pris en compte pour cette personne à la requête suivante
- [ ] Un droit retiré est effectif à la requête suivante, sans nouvelle connexion requise
- [ ] Un compte désactivé est refusé à la requête suivante, sans suppression de ses droits
- [ ] Une personne sans droit sur un Data Product ne peut pas accéder à ce Data Product
