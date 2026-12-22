from django.db import models
from django.db.models import F, Q

from pis_server.core.fields import in_space, one_of, pk, positive, space, text_size


class Document(models.Model):
    id = pk()
    space = space()
    title = models.TextField()
    classification_code = models.TextField(default="CONFIDENTIAL")
    status = models.TextField(default="ACTIVE")
    current_version_no = models.BigIntegerField(null=True)
    row_version = models.BigIntegerField(default=1)
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "documents_document"
        constraints = [
            text_size("document_title_size", "title", 200),
            one_of(
                "document_classification",
                "classification_code",
                ("PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"),
            ),
            one_of("document_status", "status", ("ACTIVE", "ARCHIVED")),
            positive("document_version_positive", "row_version"),
            in_space("document_in_space"),
        ]


class DocumentVersion(models.Model):
    """Fichier précis. Seule une version READY peut être montrée ou servir de preuve."""

    id = pk()
    space = space()
    document_id = models.UUIDField()
    version_no = models.BigIntegerField()
    storage_key = models.TextField(unique=True)
    original_filename = models.TextField()
    media_type = models.TextField()
    byte_size = models.BigIntegerField()
    sha256 = models.TextField()
    availability = models.TextField(default="PREPARING")
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "documents_document_version"
        constraints = [
            positive("docversion_no", "version_no"),
            positive("docversion_size", "byte_size"),
            models.CheckConstraint(name="docversion_sha256", condition=Q(sha256__regex=r"^[0-9a-f]{64}$")),
            one_of("docversion_availability", "availability", ("PREPARING", "READY", "UNAVAILABLE")),
            in_space("docversion_in_space"),
            in_space("docversion_no_unique", "document_id", "version_no"),
        ]


class Evidence(models.Model):
    """Endroit précis d'une version de document, ou source enregistrée. Jamais les deux."""

    id = pk()
    space = space()
    document_version_id = models.UUIDField(null=True)
    source_record_id = models.UUIDField(null=True)
    page_no = models.IntegerField(null=True)
    location_note = models.TextField(null=True)
    created_at = models.DateTimeField()
    created_by = models.UUIDField()

    class Meta:
        db_table = "documents_evidence"
        constraints = [
            in_space("evidence_in_space"),
            models.CheckConstraint(
                name="evidence_one_anchor",
                condition=Q(document_version_id=None, source_record_id__isnull=False)
                | Q(document_version_id__isnull=False, source_record_id=None),
            ),
            models.CheckConstraint(
                name="evidence_page",
                condition=Q(page_no=None) | Q(page_no__gte=1, document_version_id__isnull=False),
            ),
        ]


class EvidenceLink(models.Model):
    """Ce que la preuve dit d'une valeur. Un lien se révoque, il ne s'efface pas."""

    id = pk()
    space = space()
    evidence_id = models.UUIDField()
    assertion_id = models.UUIDField()
    relation_code = models.TextField()
    justification = models.TextField(null=True)
    created_at = models.DateTimeField()
    created_by = models.UUIDField()
    revoked_at = models.DateTimeField(null=True)
    revoked_by = models.UUIDField(null=True)
    revoked_reason = models.TextField(null=True)
    row_version = models.BigIntegerField(default=1)

    class Meta:
        db_table = "documents_evidence_link"
        constraints = [
            one_of("link_relation", "relation_code", ("SUPPORTS", "CONTRADICTS", "CONTEXTUALIZES")),
            positive("link_version", "row_version"),
            in_space("link_in_space"),
            models.CheckConstraint(
                name="link_revocation",
                condition=Q(revoked_at=None, revoked_by=None, revoked_reason=None)
                | Q(revoked_at__gte=F("created_at"), revoked_by__isnull=False, revoked_reason__isnull=False),
            ),
            models.UniqueConstraint(
                name="one_active_link",
                fields=["space", "evidence_id", "assertion_id"],
                condition=Q(revoked_at=None),
            ),
        ]
        indexes = [
            models.Index(
                name="active_links_by_assertion",
                fields=["space", "assertion_id"],
                condition=Q(revoked_at=None),
            )
        ]
