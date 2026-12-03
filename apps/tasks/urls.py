from django.urls import path

from .views import (
    CommentDetailView,
    MyTasksView,
    ProjectTaskListCreateView,
    TaskCommentListCreateView,
    TaskDetailView,
)

urlpatterns = [
    path("projects/<int:project_id>/tasks/", ProjectTaskListCreateView.as_view(), name="project-tasks"),
    path("tasks/my/", MyTasksView.as_view(), name="my-tasks"),
    path("tasks/<int:pk>/", TaskDetailView.as_view(), name="task-detail"),
    path("tasks/<int:task_id>/comments/", TaskCommentListCreateView.as_view(), name="task-comments"),
    path("comments/<int:pk>/", CommentDetailView.as_view(), name="comment-detail"),
]
