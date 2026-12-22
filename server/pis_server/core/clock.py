from datetime import UTC, datetime


def now() -> datetime:
    """Heure du serveur, relue à chaque appel et non au début de la transaction."""
    return datetime.now(UTC)
