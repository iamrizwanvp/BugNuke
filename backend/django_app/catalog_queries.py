"""Project-scoped lookups of pinned catalog revisions."""

from backend.catalog import validate_reference

from .models import CatalogRevision


def resolve_revision(project_id, ref, kind, approved=False, missing_status=422):
    row = CatalogRevision.objects.filter(
        project_id=project_id, id=ref.id, revision=ref.revision, kind=kind
    ).first()
    return validate_reference(row, kind, approved, missing_status)
