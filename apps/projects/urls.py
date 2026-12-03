from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import LabelDetailView, ProjectLabelListCreateView, ProjectViewSet

router = SimpleRouter()
router.register("projects", ProjectViewSet, basename="project")

urlpatterns = [
    path("projects/<int:project_id>/labels/", ProjectLabelListCreateView.as_view(), name="project-labels"),
    path("labels/<int:pk>/", LabelDetailView.as_view(), name="label-detail"),
    *router.urls,
]
