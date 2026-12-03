import django_filters
from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Value, When
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter

from .models import Task, TaskLabel


class TaskFilter(django_filters.FilterSet):
    """?status=todo&priority=high&assignee=me&label=bug&due_before=2026-12-31"""

    status = django_filters.ChoiceFilter(choices=Task.Status.choices)
    priority = django_filters.ChoiceFilter(choices=Task.Priority.choices)
    assignee = django_filters.CharFilter(
        method="filter_assignee", help_text="A user id, `me`, or `none` for unassigned tasks."
    )
    label = django_filters.CharFilter(method="filter_label", help_text="Label name (case-insensitive).")
    due_before = django_filters.DateFilter(field_name="due_date", lookup_expr="lte")
    due_after = django_filters.DateFilter(field_name="due_date", lookup_expr="gte")
    overdue = django_filters.BooleanFilter(method="filter_overdue")

    class Meta:
        model = Task
        fields = ["status", "priority", "assignee", "label", "due_before", "due_after", "overdue"]

    def filter_assignee(self, queryset, name, value):
        value = value.strip().lower()
        if value == "me":
            return queryset.filter(assignee=self.request.user)
        if value == "none":
            return queryset.filter(assignee__isnull=True)
        if not value.isdigit():
            raise ValidationError({"assignee": ["Use a user id, 'me' or 'none'."]})
        return queryset.filter(assignee_id=int(value))

    def filter_label(self, queryset, name, value):
        # Exists() instead of a join, so a task never appears twice.
        tagged = TaskLabel.objects.filter(task=OuterRef("pk"), label__name__iexact=value.strip())
        return queryset.filter(Exists(tagged))

    def filter_overdue(self, queryset, name, value):
        overdue = Q(due_date__lt=timezone.localdate()) & ~Q(status=Task.Status.DONE)
        return queryset.filter(overdue) if value else queryset.exclude(overdue)


# Status and priority are stored as text; sort them by meaning, not alphabetically.
PRIORITY_RANK = Case(
    When(priority=Task.Priority.LOW, then=Value(1)),
    When(priority=Task.Priority.MEDIUM, then=Value(2)),
    When(priority=Task.Priority.HIGH, then=Value(3)),
    output_field=IntegerField(),
)
STATUS_RANK = Case(
    When(status=Task.Status.TODO, then=Value(1)),
    When(status=Task.Status.IN_PROGRESS, then=Value(2)),
    When(status=Task.Status.DONE, then=Value(3)),
    output_field=IntegerField(),
)
RANKED_FIELDS = {"priority": "priority_rank", "status": "status_rank"}


class TaskOrderingFilter(OrderingFilter):
    """?ordering=-priority,due_date with priority/status ordered low<medium<high, todo<in_progress<done."""

    def filter_queryset(self, request, queryset, view):
        ordering = self.get_ordering(request, queryset, view)
        if not ordering:
            return queryset
        mapped = []
        for term in ordering:
            desc = term.startswith("-")
            field = term.lstrip("-")
            if field in RANKED_FIELDS:
                field = RANKED_FIELDS[field]
            mapped.append(f"-{field}" if desc else field)
        if any(t.lstrip("-") == "priority_rank" for t in mapped):
            queryset = queryset.annotate(priority_rank=PRIORITY_RANK)
        if any(t.lstrip("-") == "status_rank" for t in mapped):
            queryset = queryset.annotate(status_rank=STATUS_RANK)
        return queryset.order_by(*mapped, "-id")
