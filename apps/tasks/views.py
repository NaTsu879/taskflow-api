from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, permissions
from rest_framework.filters import SearchFilter

from apps.projects.views import ProjectFromURLMixin

from . import services
from .filters import TaskFilter, TaskOrderingFilter
from .models import Comment, Task
from .permissions import IsCommentAuthorOrReadOnly, TaskDeletePermission
from .serializers import CommentSerializer, TaskSerializer


class TaskListMixin:
    """Shared filtering, search and ordering for task lists."""

    serializer_class = TaskSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, TaskOrderingFilter]
    filterset_class = TaskFilter
    search_fields = ["title", "description"]
    ordering_fields = ["priority", "status", "due_date", "created_at", "updated_at", "title"]
    ordering = ["-created_at"]


@extend_schema(tags=["tasks"])
@extend_schema_view(
    get=extend_schema(summary="List a project's tasks (filter, search, sort, paginate)"),
    post=extend_schema(summary="Create a task in a project"),
)
class ProjectTaskListCreateView(TaskListMixin, ProjectFromURLMixin, generics.ListCreateAPIView):
    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Task.objects.none()
        return Task.objects.filter(project=self.get_project()).with_relations()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if "project_id" in self.kwargs:
            context["project"] = self.get_project()
        return context


@extend_schema(tags=["tasks"], summary="Tasks assigned to you, across all your projects")
class MyTasksView(TaskListMixin, generics.ListAPIView):
    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Task.objects.none()
        user = self.request.user
        return Task.objects.for_user(user).filter(assignee=user).with_relations()


@extend_schema(tags=["tasks"])
@extend_schema_view(
    get=extend_schema(summary="Get a task"),
    patch=extend_schema(summary="Update a task"),
    delete=extend_schema(summary="Delete a task (project owner or task creator)"),
)
class TaskDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated, TaskDeletePermission]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Task.objects.none()
        return Task.objects.for_user(self.request.user).with_relations()


@extend_schema(tags=["comments"])
@extend_schema_view(
    get=extend_schema(summary="List comments on a task"),
    post=extend_schema(summary="Comment on a task"),
)
class TaskCommentListCreateView(generics.ListCreateAPIView):
    serializer_class = CommentSerializer
    filter_backends = []

    def get_task(self) -> Task:
        if not hasattr(self, "_task"):
            self._task = get_object_or_404(
                Task.objects.for_user(self.request.user), pk=self.kwargs["task_id"]
            )
        return self._task

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Comment.objects.none()
        return Comment.objects.filter(task=self.get_task()).select_related("author")

    def perform_create(self, serializer):
        serializer.instance = services.create_comment(
            task=self.get_task(),
            author=self.request.user,
            body=serializer.validated_data["body"],
        )


@extend_schema(tags=["comments"])
@extend_schema_view(
    get=extend_schema(summary="Get a comment"),
    patch=extend_schema(summary="Edit your comment"),
    delete=extend_schema(summary="Delete your comment"),
)
class CommentDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticated, IsCommentAuthorOrReadOnly]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Comment.objects.none()
        visible_tasks = Task.objects.for_user(self.request.user)
        return Comment.objects.filter(task__in=visible_tasks).select_related("author")
