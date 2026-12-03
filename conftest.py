import factory
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.projects.models import Label, Project, ProjectMember
from apps.projects.services import create_project
from apps.tasks.models import Comment, Task

PASSWORD = "Str0ng-Passw0rd!"


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    name = factory.Sequence(lambda n: f"User {n}")
    password = factory.django.Password(PASSWORD)


class ProjectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Project

    name = factory.Sequence(lambda n: f"Project {n}")
    owner = factory.SubFactory(UserFactory)

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return create_project(**kwargs)  # also creates the owner's membership


class LabelFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Label

    project = factory.SubFactory(ProjectFactory)
    name = factory.Sequence(lambda n: f"label{n}")
    color = "#e5484d"


class TaskFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Task

    project = factory.SubFactory(ProjectFactory)
    title = factory.Sequence(lambda n: f"Task {n}")
    created_by = factory.LazyAttribute(lambda o: o.project.owner)


class CommentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Comment

    task = factory.SubFactory(TaskFactory)
    author = factory.LazyAttribute(lambda o: o.task.project.owner)
    body = "A comment"


def add_member(project, user):
    return ProjectMember.objects.create(project=project, user=user, role=ProjectMember.Role.MEMBER)


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache; start every test with a clean slate."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def owner(db):
    return UserFactory(name="Olivia Owner")


@pytest.fixture
def member(db):
    return UserFactory(name="Bob Karim")


@pytest.fixture
def outsider(db):
    return UserFactory(name="Oscar Outsider")


@pytest.fixture
def project(owner, member):
    proj = ProjectFactory(owner=owner, name="Website")
    add_member(proj, member)
    return proj


@pytest.fixture
def client_for():
    """client_for(user) -> an APIClient authenticated as that user."""

    def make(user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    return make
