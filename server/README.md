# Serveur PIS

Première partie du parcours « attestation » : le modèle de données complet et la correction d'une date. Le serveur utilise Django 5.2 (version à support long), Django REST Framework et PostgreSQL 16. Les données d'essai sont fictives.

| Dossier | Rôle |
|---|---|
| `pis_server/domain/` | Règles métier pures en Python typé, sans Django |
| `pis_server/<domaine>/models.py` | Tables d'un domaine : access, registry, timeline, provenance, documents, commitments |
| `pis_server/core/sql/integrity.sql` | Clés étrangères composites, forme des périodes et déclencheurs |
| `pis_server/timeline/corrections.py` | Commande CorrectLifeEvent, en une seule transaction |
| `pis_server/timeline/queries.py` | Lectures autorisées |

## Installer et essayer

Il faut Python 3.12 et une base PostgreSQL 16 dont l'utilisateur peut créer des bases. Depuis `server/` :

```sh
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
export PIS_DEBUG=1 PIS_DB_HOST=localhost PIS_DB_USER=postgres
python manage.py test
```

Ajouter `PIS_DB_PASSWORD` si la base demande un mot de passe. Sans `PIS_DEBUG=1`, `PIS_SECRET_KEY`, `PIS_RECEIPT_KEY` et `PIS_ALLOWED_HOSTS` sont à définir. Changer `PIS_RECEIPT_KEY` empêche de reconnaître les commandes déjà enregistrées.

## API disponible

| Méthode et route | Effet |
|---|---|
| `GET /api/v2/life-events/{event_id}/cases/{case_id}` | Valeur actuelle, autres choix et versions à renvoyer |
| `POST /api/v2/life-events/{event_id}/corrections` | Retient une autre valeur et crée la révision suivante |

La correction demande un en-tête `Idempotency-Key` (UUID), gardé identique lors d'un nouvel essai. Un objet absent et un objet interdit donnent la même réponse `404`. Une session absente donne `403 session_required`, une base indisponible `503 service_unavailable`.

## Pas encore là

Créer un espace, enregistrer un événement, déposer un PDF, ouvrir un dossier et se connecter n'ont pas encore de route. Les essais préparent ces données directement en base.
