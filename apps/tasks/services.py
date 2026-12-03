"""Business rules for tasks and comments."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.projects.models import Label, Project, ProjectMember

from .models import Comment, Task

NOT_A_MEMBER = "This user is not a member of the project."
WRONG_PROJECT_LABEL = "Label {ids} does not belong to this project."


def validate_assignee(project: Project, assignee) -> None:
    if assignee is None:
        return
    if not ProjectMember.objects.filter(project=project, user=assignee).exists():
        raise ValidationError({"assignee_id": [NOT_A_MEMBER]})


def validate_labels(project: Project, labels: list[Label]) -> None:
    foreign = sorted(label.pk for label in labels if label.project_id != project.pk)
    if foreign:
        ids = ", ".join(str(pk) for pk in foreign)
        raise ValidationError({"label_ids": [WRONG_PROJECT_LABEL.format(ids=ids)]})


def _apply_completion(task: Task, previous_status: str | None) -> None:
    """completed_at is set when a task moves to done and cleared when it leaves done."""
    if task.status == Task.Status.DONE and previous_status != Task.Status.DONE:
        task.completed_at = timezone.now()
    elif task.status != Task.Status.DONE:
        task.completed_at = None


@transaction.atomic
def create_task(*, project: Project, created_by, labels: list[Label] | None = None, **fields) -> Task:
    validate_assignee(project, fields.get("assignee"))
    validate_labels(project, labels or [])
    task = Task(project=project, created_by=created_by, **fields)
    _apply_completion(task, previous_status=None)
    task.save()
    if labels:
        task.labels.set(labels)
    return task


@transaction.atomic
def update_task(task: Task, *, labels: list[Label] | None = None, **fields) -> Task:
    if "assignee" in fields:
        validate_assignee(task.project, fields["assignee"])
    if labels is not None:
        validate_labels(task.project, labels)

    previous_status = task.status
    for name, value in fields.items():
        setattr(task, name, value)
    _apply_completion(task, previous_status)
    task.save()
    if labels is not None:
        task.labels.set(labels)
    return task


def create_comment(*, task: Task, author, body: str) -> Comment:
    return Comment.objects.create(task=task, author=author, body=body)
