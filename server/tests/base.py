from django.apps import apps
from django.test import TransactionTestCase

from tests.scenario import seed


class ScenarioCase(TransactionTestCase):
    """Vraies transactions : les contrôles différés ne se déclenchent qu'à la validation."""

    def setUp(self):
        seed()

    def snapshot(self):
        models = [m for m in apps.get_models() if m.__module__.startswith("pis_server.")]
        return {m._meta.db_table: sorted(map(str, m.objects.values_list())) for m in models}
