from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Count, Exists, OuterRef, Subquery


class ProjectQuerySet(models.QuerySet):
    def for_user(self, user):
        """Projects the user belongs to. Exists() keeps later Count() annotations correct."""
        membership = ProjectMember.objects.filter(project=OuterRef("pk"), user=user)
        return self.filter(Exists(membership))

    def with_stats_for(self, user):
        """Annotate member_count and the requesting user's role."""
        role = ProjectMember.objects.filter(project=OuterRef("pk"), user=user).values("role")[:1]
        return self.annotate(
            member_count=Count("memberships", distinct=True),
            my_role=Subquery(role),
        )


class Project(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_projects"
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="ProjectMember", related_name="projects"
    )
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProjectQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.name


class ProjectMember(models.Model):
    """Through table so membership can carry a role and join date."""

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["joined_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["project", "user"], name="unique_project_member"),
        ]

    def __str__(self):
        return f"{self.user} in {self.project} ({self.role})"


hex_color = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Enter a colour like #e5484d.")


class Label(models.Model):
    """Labels belong to a project, so two teams can each have their own 'bug' label."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="labels")
    name = models.CharField(max_length=50)
    color = models.CharField(max_length=7, default="#8b8d98", validators=[hex_color])

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["project", "name"], name="unique_label_per_project"),
        ]

    def __str__(self):
        return f"{self.name} ({self.project_id})"
