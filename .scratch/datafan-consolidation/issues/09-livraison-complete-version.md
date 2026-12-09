# 09 : Livraison complète par version

**What to build :** Une personne autorisée voit la liste des Data Products pour lesquels elle a un droit, et télécharge une Livraison complète d'une version donnée. La Livraison contient tout le socle d'attributs et indique la version du Data Product qu'elle contient. Une personne sans droit ne peut télécharger aucune Livraison de ce Data Product.

**Blocked by :**
- 08 : Accès authentifié et droits

**Status:** ready-for-agent

- [ ] L'interface web affiche la liste des Data Products pour lesquels la personne a un droit, et seulement ceux-là
- [ ] Depuis l'interface web, la personne peut télécharger une Livraison d'une version donnée
- [ ] Le téléchargement d'une version donnée retourne une Livraison complète
- [ ] La Livraison contient l'ensemble du socle d'attributs
- [ ] La Livraison indique la version du Data Product qu'elle contient
- [ ] Une demande de Livraison sans droit est refusée
