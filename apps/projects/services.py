"""Business rules for projects, members and labels. Views call these; tests exercise them directly."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import Label, Project, ProjectMember

User = get_user_model()


@transaction.atomic
def create_project(*, owner, name: str, description: str = "", is_archived: bool = False) -> Project:
    project = Project.objects.create(owner=owner, name=name, description=description, is_archived=is_archived)
    ProjectMember.objects.create(project=project, user=owner, role=ProjectMember.Role.OWNER)
    return project


def add_member(*, project: Project, email: str) -> ProjectMember:
    user = User.objects.filter(email__iexact=email.strip()).first()
    if user is None:
        raise ValidationError({"email": ["No user with this email address."]})
    if ProjectMember.objects.filter(project=project, user=user).exists():
        raise ValidationError({"email": ["This user is already a member of the project."]})
    return ProjectMember.objects.create(project=project, user=user, role=ProjectMember.Role.MEMBER)


@transaction.atomic
def remove_member(*, project: Project, user_id: int, acting_user) -> None:
    """The owner can remove anyone but themselves; a member can remove (leave) only themselves.

    Tasks in this project assigned to the removed user become unassigned, because
    an assignee must always be a member.
    """
    membership = ProjectMember.objects.filter(project=project, user_id=user_id).first()
    if membership is None:
        raise Http404
    acting_is_owner = project.owner_id == acting_user.id
    if not acting_is_owner and acting_user.id != membership.user_id:
        raise PermissionDenied("Only the project owner can remove other members.")
    if membership.role == ProjectMember.Role.OWNER:
        raise ValidationError({"user": ["The project owner can't be removed. Delete the project instead."]})

    from apps.tasks.models import Task  # local import: tasks depends on projects, not the reverse

    Task.objects.filter(project=project, assignee_id=user_id).update(assignee=None)
    membership.delete()


def is_member(project: Project, user) -> bool:
    return ProjectMember.objects.filter(project=project, user=user).exists()


def validate_label_name_unique(*, project: Project, name: str, instance: Label | None = None) -> None:
    clash = Label.objects.filter(project=project, name__iexact=name)
    if instance is not None:
        clash = clash.exclude(pk=instance.pk)
    if clash.exists():
        raise ValidationError({"name": ["This project already has a label with this name."]})


def project_stats(project: Project) -> dict:
    """Task counts by status and priority, overdue count, and per-member workload."""
    from apps.tasks.models import Task

    tasks = Task.objects.filter(project=project)
    today = timezone.localdate()

    by_status = {choice: 0 for choice in Task.Status.values}
    for row in tasks.values("status").annotate(n=Count("id")):
        by_status[row["status"]] = row["n"]

    by_priority = {choice: 0 for choice in Task.Priority.values}
    for row in tasks.values("priority").annotate(n=Count("id")):
        by_priority[row["priority"]] = row["n"]

    overdue = tasks.filter(due_date__lt=today).exclude(status=Task.Status.DONE).count()

    members = (
        ProjectMember.objects.filter(project=project)
        .select_related("user")
        .annotate(
            total=Count("user__assigned_tasks", filter=Q(user__assigned_tasks__project=project)),
            open=Count(
                "user__assigned_tasks",
                filter=Q(user__assigned_tasks__project=project)
                & ~Q(user__assigned_tasks__status=Task.Status.DONE),
            ),
        )
        .order_by("user__name")
    )
    per_member = [
        {
            "user": {"id": m.user_id, "name": m.user.name},
            "role": m.role,
            "total": m.total,
            "open": m.open,
            "done": m.total - m.open,
        }
        for m in members
    ]

    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "by_priority": by_priority,
        "overdue": overdue,
        "unassigned": tasks.filter(assignee__isnull=True).count(),
        "per_member": per_member,
    }
