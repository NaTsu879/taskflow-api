from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import services
from .models import Label, Project, ProjectMember
from .permissions import IsLabelProjectOwnerOrReadOnly, IsProjectOwnerOrReadOnly
from .serializers import (
    AddMemberSerializer,
    LabelSerializer,
    ProjectMemberSerializer,
    ProjectSerializer,
    ProjectStatsSerializer,
)


class ProjectFromURLMixin:
    """For nested routes like /projects/{project_id}/tasks/: load the project or 404 for non-members."""

    project_url_kwarg = "project_id"

    def get_project(self) -> Project:
        if not hasattr(self, "_project"):
            self._project = get_object_or_404(
                Project.objects.for_user(self.request.user),
                pk=self.kwargs[self.project_url_kwarg],
            )
        return self._project


@extend_schema_view(
    list=extend_schema(summary="List your projects"),
    create=extend_schema(summary="Create a project (you become its owner)"),
    retrieve=extend_schema(summary="Get a project (members)"),
    partial_update=extend_schema(summary="Rename or archive a project (owner)"),
    destroy=extend_schema(summary="Delete a project (owner)"),
)
@extend_schema(tags=["projects"])
class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [permissions.IsAuthenticated, IsProjectOwnerOrReadOnly]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["is_archived"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at", "updated_at"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Project.objects.none()
        user = self.request.user
        # Explicit order_by: Meta.ordering is dropped on GROUP BY queries (the Count annotation).
        return (
            Project.objects.for_user(user)
            .with_stats_for(user)
            .select_related("owner")
            .order_by("-created_at", "-id")
        )

    def perform_create(self, serializer):
        serializer.save()
        # Re-read so the response carries the annotated my_role / member_count.
        serializer.instance = self.get_queryset().get(pk=serializer.instance.pk)

    @extend_schema(summary="Task statistics for a project", responses=ProjectStatsSerializer)
    @action(detail=True, methods=["get"])
    def stats(self, request, pk=None):
        return Response(services.project_stats(self.get_object()))

    @extend_schema(
        methods=["GET"],
        summary="List project members",
        responses=ProjectMemberSerializer(many=True),
    )
    @extend_schema(
        methods=["POST"],
        summary="Add a member by email (owner)",
        request=AddMemberSerializer,
        responses={201: ProjectMemberSerializer},
    )
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def members(self, request, pk=None):
        project = self.get_object()  # POST is a write, so this enforces owner-only
        if request.method == "POST":
            serializer = AddMemberSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            membership = services.add_member(project=project, email=serializer.validated_data["email"])
            return Response(ProjectMemberSerializer(membership).data, status=status.HTTP_201_CREATED)
        memberships = ProjectMember.objects.filter(project=project).select_related("user")
        return Response(ProjectMemberSerializer(memberships, many=True).data)

    @extend_schema(
        summary="Remove a member (owner), or leave the project (yourself)",
        responses={204: OpenApiResponse(description="Removed")},
    )
    @action(
        detail=True,
        methods=["delete"],
        url_path=r"members/(?P<user_id>[0-9]+)",
        permission_classes=[permissions.IsAuthenticated],
    )
    def remove_member(self, request, pk=None, user_id=None):
        project = self.get_object()
        services.remove_member(project=project, user_id=int(user_id), acting_user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["labels"])
@extend_schema_view(
    get=extend_schema(summary="List a project's labels"),
    post=extend_schema(summary="Create a label in a project"),
)
class ProjectLabelListCreateView(ProjectFromURLMixin, generics.ListCreateAPIView):
    serializer_class = LabelSerializer
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Label.objects.none()
        return Label.objects.filter(project=self.get_project())

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if "project_id" in self.kwargs:
            context["project"] = self.get_project()
        return context

    def perform_create(self, serializer):
        serializer.save(project=self.get_project())


@extend_schema(tags=["labels"])
@extend_schema_view(
    get=extend_schema(summary="Get a label"),
    patch=extend_schema(summary="Rename or recolour a label (owner)"),
    delete=extend_schema(summary="Delete a label (owner)"),
)
class LabelDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = LabelSerializer
    permission_classes = [permissions.IsAuthenticated, IsLabelProjectOwnerOrReadOnly]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Label.objects.none()
        projects = Project.objects.for_user(self.request.user)
        return Label.objects.filter(project__in=projects).select_related("project")
