from rest_framework import permissions

from apps.projects.permissions import is_project_owner


class TaskDeletePermission(permissions.BasePermission):
    """Any member can read and edit a task; only the project owner or the task's creator can delete it."""

    message = "Only the project owner or the task's creator can delete this task."

    def has_object_permission(self, request, view, obj):
        if request.method != "DELETE":
            return True
        return obj.created_by_id == request.user.id or is_project_owner(request.user, obj.project)


class IsCommentAuthorOrReadOnly(permissions.BasePermission):
    message = "Only the comment's author can change it."

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or obj.author_id == request.user.id
