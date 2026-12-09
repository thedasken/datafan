# Authentification propre à l'Application cliente, LDAP écarté pour l'instant

LDAP, pourtant source faisant autorité pour les personnes, n'est pas accessible hors production : il est hébergé sur l'intranet. L'Application cliente utilise donc une authentification propre à l'application (comptes créés par un administrateur DATA FAN, sans auto-inscription) pour pouvoir être développée et testée avant la mise en production. LDAP pourra remplacer ce mécanisme ultérieurement, une fois accessible depuis l'environnement d'authentification.
