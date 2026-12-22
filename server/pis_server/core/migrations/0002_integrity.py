from pathlib import Path

from django.db import migrations

# Le contenu appliqué ne change plus : toute évolution passe par une nouvelle migration.
SQL = Path(__file__).parent.parent / "sql" / "integrity.sql"


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
        ("access", "0001_initial"),
        ("registry", "0001_initial"),
        ("documents", "0001_initial"),
        ("provenance", "0001_initial"),
        ("timeline", "0001_initial"),
        ("commitments", "0001_initial"),
    ]
    operations = [migrations.RunSQL(SQL.read_text(encoding="utf-8"))]
