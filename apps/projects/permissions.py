"""Object-level rules.

Visibility (member or not) is enforced by filtering querysets, so non-members get 404.
These classes only decide what a member may *change*, and answer 403 when they may not.
"""

from rest_framework import permissions


def is_project_owner(user, project) -> bool:
    return project.owner_id == user.id


class IsProjectOwnerOrReadOnly(permissions.BasePermission):
    """For Project objects: members read, the owner writes."""

    message = "Only the project owner can do this."

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or is_project_owner(request.user, obj)


class IsLabelProjectOwnerOrReadOnly(permissions.BasePermission):
    message = "Only the project owner can change labels."

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or is_project_owner(request.user, obj.project)
