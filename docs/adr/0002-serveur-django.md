# ADR-0002 - Serveur Django pour R1

**Statut** Acceptée le 22 décembre 2026, complétée le même jour

**Périmètre** Serveur, clients, exploitation, sauvegarde et effacement de la R1

La R1 est un seul serveur Django, installé sur le Mac de son utilisateur, avec une base PostgreSQL et une interface Web. Les points marqués « à construire » ne sont pas encore dans le code.

## Décision

- Le serveur utilise Django, Django REST Framework et PostgreSQL. Il vit dans `server/`, distribution `pis-server`, module `pis_server`.
- Les règles métier sont en Python typé dans `pis_server/domain/`, sans dépendance à Django. Les cas d'usage peuvent appeler l'ORM directement. Le noyau Rust reste au laboratoire. Le serveur rejoue les cas communs de `contracts/` pour détecter une divergence.
- Le Web est le seul client de la R1. Les applications de bureau, mobile et en ligne de commande viennent après.
- Il n'y a qu'un serveur. Tout service supplémentaire, FastAPI compris, demande son propre ADR et n'écrit jamais dans les données de référence.
- Un droit porte sur une action et vaut pour tout l'espace personnel. Lire un document demande un droit séparé. Le droit par ressource devient obligatoire avant tout partage avec une deuxième personne. Le profil du noyau, qui porte sur un événement, ne s'applique pas au serveur.
- Une date est un jour, un mois, une année ou une valeur inconnue. Chaque borne d'une période accepte ces quatre formes. Une fin vide signifie « toujours en cours ».

La R1 comprend l'attestation, les contextes de vie, les engagements, la recherche, l'import manuel, l'export, l'effacement et la restauration. Elle exclut l'entrepôt analytique, les connecteurs et les agents.

## Exploitation (à construire)

- Django et PostgreSQL écoutent uniquement sur `127.0.0.1`. Si le serveur quitte le Mac, HTTPS devient obligatoire et cet ADR est à revoir.
- FileVault est activé et [chiffre le volume](https://support.apple.com/guide/security/sec4c6dc1b6e).
- Les PDF vont dans un dossier privé, rangé par espace, hors du dépôt Git et de tout dossier synchronisé.
- Les secrets sont lus dans l'environnement, jamais dans le code ni dans les journaux.
- Hors mode DEBUG, les cookies sont `Secure`. WebKit ne les accepte sur `localhost` que [depuis avril 2026](https://bugs.webkit.org/show_bug.cgi?id=281149). La connexion est à essayer dans la version de Safari utilisée.

## Sauvegarde, restauration et effacement (à construire)

- Une sauvegarde chiffrée part chaque jour sur un disque externe : la base avec `pg_dump`, puis les fichiers, sans effacement pendant la copie. Si le disque est absent, PIS signale le retard.
- L'outil retenu est restic, qui [chiffre tout son contenu](https://restic.readthedocs.io/en/stable/100_references.html). Son mot de passe est conservé hors du Mac.
- L'objectif est de perdre au plus 24 heures de saisie et de repartir en moins de 4 heures. Il reste à mesurer.
- La restauration se fait dans une base et un dossier séparés, avec les sessions et les droits inactifs.
- Un registre garde les identifiants opaques des données effacées et des droits retirés, sans leur contenu. Sa copie la plus récente est appliquée après une restauration, avant d'ouvrir l'accès. Chaque effacement et chaque retrait de droit déclenche une sauvegarde.
- Une révision ne se modifie pas, mais la personne peut la faire effacer.

| Donnée | Conservation |
|---|---|
| Événements, révisions, preuves, PDF, engagements | Jusqu'à leur effacement par la personne |
| Données effacées | Retirées tout de suite de la base et des fichiers, sous 30 jours des sauvegardes |
| Sauvegardes, reçus de commande, journaux techniques sans contenu personnel | 30 jours |
| Paquets d'export préparés, dépôts de fichiers interrompus | 24 heures |
| Registre des effacements et des retraits | Jusqu'à la fermeture de l'espace et l'expiration de sa dernière sauvegarde |

PIS ne peut pas effacer un export déjà copié ailleurs.

## Import et export (à construire)

- L'export est un ZIP : des fichiers JSON en UTF-8, les PDF autorisés et un manifeste avec la version du format, la date, la liste des fichiers et leurs empreintes SHA-256. Les droits n'y figurent pas.
- L'import manuel accepte ce format JSON ou un CSV d'événements à colonnes fixes, jusqu'à 1 000 lignes, avec un aperçu avant l'écriture. Il n'écrase jamais un fait validé.

## Conséquences

- Django ne déclare pas de clé étrangère composite. Les modèles gardent des UUID simples, et `core/sql/integrity.sql` ajoute les clés étrangères qui contiennent `space_id`. PostgreSQL est donc obligatoire, y compris pour les essais, et chaque nouvelle table demande sa part de SQL.
- Des déclencheurs empêchent de modifier une révision ou une valeur enregistrée, et de publier une révision incomplète. Ils n'empêchent pas la suppression, nécessaire à l'effacement.
- Les écritures d'un même espace passent l'une après l'autre, sous le verrou de sa ligne. Deux espaces ne s'attendent pas.
- Une première restauration est essayée dès que PIS stocke des fichiers.
- Aucune donnée réelle n'entre dans PIS avant que l'export, l'effacement et la restauration soient vérifiés ensemble, et sans l'accord explicite du porteur du projet.

## Budget

- Une seule personne construit et maintient la R1, à temps partiel. Le travail se découpe en petites étapes, relues et essayées en 30 minutes environ.
- La R1 ne demande aucun abonnement. Le seul achat possible est un disque externe pour les sauvegardes.
- Un composant qui demande une surveillance quotidienne est écarté.

## Réexamen

Revoir cet ADR si l'un de ces faits se produit :

- PIS doit être joignable hors du Mac.
- Une deuxième personne reçoit un accès.
- L'attente sur le verrou devient mesurable.
- Une règle justifie le coût d'un appel au noyau Rust.
