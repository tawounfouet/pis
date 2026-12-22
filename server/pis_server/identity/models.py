import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Compte de connexion. Un compte n'est pas une personne du registre."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
