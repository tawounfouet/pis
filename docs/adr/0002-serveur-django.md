# ADR-0002 - Serveur Django pour R1

**Statut** Acceptée le 22 décembre 2026

## Décision

- Le serveur R1 utilise Django, Django REST Framework et PostgreSQL. Il vit dans `server/`, distribution `pis-server`, module `pis_server`.
- Les règles métier sont en Python typé dans `pis_server/domain/`, sans dépendance à Django. Le noyau Rust reste au laboratoire. Le serveur rejoue les cas communs de `contracts/` pour détecter une divergence.
- Un droit vaut pour tout l'espace personnel. Le profil du noyau, qui porte sur un événement, ne s'applique pas au serveur.
- Une date est un jour, un mois, une année ou une valeur inconnue. Chaque borne d'une période accepte ces quatre formes. Une fin vide signifie « toujours en cours ».

## Conséquences

- Django ne déclare pas de clé étrangère composite. Les modèles gardent des UUID simples, et `core/sql/integrity.sql` ajoute les clés étrangères qui contiennent `space_id`. PostgreSQL est donc obligatoire, y compris pour les essais.
- Des déclencheurs empêchent de modifier une révision ou une valeur enregistrée, et de publier une révision incomplète.
- Les écritures d'un même espace passent l'une après l'autre, sous le verrou de sa ligne. Deux espaces ne s'attendent pas.

## Réexamen

Revoir ce choix si l'attente sur le verrou devient mesurable, ou si une règle justifie le coût d'un appel au noyau Rust.
