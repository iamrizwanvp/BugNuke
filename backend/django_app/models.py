"""ORM mappings for existing tables owned by Alembic."""

from django.db import models


class Organization(models.Model):
    id = models.UUIDField(primary_key=True)
    name = models.TextField()

    class Meta:
        managed = False
        db_table = "organization"


class Project(models.Model):
    id = models.UUIDField(primary_key=True)
    name = models.TextField()
    organization = models.ForeignKey(Organization, on_delete=models.DO_NOTHING)

    class Meta:
        managed = False
        db_table = "project"


class ProjectMember(models.Model):
    pk = models.CompositePrimaryKey("project_id", "user_id")
    project = models.ForeignKey(Project, on_delete=models.DO_NOTHING)
    user_id = models.UUIDField()
    role = models.TextField()

    class Meta:
        managed = False
        db_table = "project_member"
