from datetime import timedelta

import pytest
from django.utils import timezone

from apps.projects.models import Project, ProjectMember
from apps.tasks.models import Task
from conftest import ProjectFactory, TaskFactory, UserFactory, add_member

pytestmark = pytest.mark.django_db

PROJECTS = "/api/v1/projects/"


def detail(project):
    return f"{PROJECTS}{project.id}/"


class TestProjectCrud:
    def test_creator_becomes_owner(self, client_for, owner):
        res = client_for(owner).post(PROJECTS, {"name": "Launch", "description": "Q1 launch"})
        assert res.status_code == 201
        assert res.data["owner"] == {"id": owner.id, "name": owner.name}
        assert res.data["my_role"] == "owner"
        assert res.data["member_count"] == 1
        membership = ProjectMember.objects.get(project_id=res.data["id"])
        assert (membership.user, membership.role) == (owner, "owner")

    def test_name_required(self, client_for, owner):
        res = client_for(owner).post(PROJECTS, {"name": ""})
        assert res.status_code == 400
        assert res.data["error"] == "validation_error"

    def test_list_shows_only_my_projects(self, client_for, project, member, outsider):
        ProjectFactory(owner=outsider)
        res = client_for(member).get(PROJECTS)
        assert res.status_code == 200
        assert [p["id"] for p in res.data["results"]] == [project.id]
        assert res.data["results"][0]["my_role"] == "member"
        assert res.data["results"][0]["member_count"] == 2

    def test_filter_archived(self, client_for, owner, project):
        archived = ProjectFactory(owner=owner, is_archived=True)
        res = client_for(owner).get(PROJECTS, {"is_archived": "true"})
        assert [p["id"] for p in res.data["results"]] == [archived.id]

    def test_non_member_gets_404(self, client_for, project, outsider):
        client = client_for(outsider)
        for method in ("get", "patch", "delete"):
            res = getattr(client, method)(detail(project))
            assert res.status_code == 404, method
            assert res.data["error"] == "not_found"

    def test_member_can_read(self, client_for, project, member):
        res = client_for(member).get(detail(project))
        assert res.status_code == 200
        assert res.data["name"] == "Website"

    def test_member_cannot_change_or_delete(self, client_for, project, member):
        client = client_for(member)
        res = client.patch(detail(project), {"name": "Hijacked"})
        assert res.status_code == 403
        assert res.data["error"] == "permission_denied"
        assert client.delete(detail(project)).status_code == 403

    def test_owner_can_rename_and_archive(self, client_for, project, owner):
        res = client_for(owner).patch(detail(project), {"name": "Renamed", "is_archived": True})
        assert res.status_code == 200
        assert (res.data["name"], res.data["is_archived"]) == ("Renamed", True)

    def test_owner_can_delete(self, client_for, project, owner):
        assert client_for(owner).delete(detail(project)).status_code == 204
        assert not Project.objects.filter(pk=project.pk).exists()

    def test_put_is_not_allowed(self, client_for, project, owner):
        res = client_for(owner).put(detail(project), {"name": "x"})
        assert res.status_code == 405
        assert res.data["error"] == "method_not_allowed"

    def test_list_query_count_does_not_grow(self, client_for, owner, django_assert_num_queries):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client = client_for(owner)
        ProjectFactory(owner=owner)
        with CaptureQueriesContext(connection) as ctx:
            client.get(PROJECTS)
        for _ in range(5):
            add_member(ProjectFactory(owner=owner), UserFactory())
        with django_assert_num_queries(len(ctx.captured_queries)):
            res = client.get(PROJECTS)
        assert res.data["count"] == 6


class TestMembers:
    def members_url(self, project):
        return f"{detail(project)}members/"

    def test_member_can_list(self, client_for, project, owner, member):
        res = client_for(member).get(self.members_url(project))
        assert res.status_code == 200
        assert [(m["user"]["id"], m["role"]) for m in res.data] == [
            (owner.id, "owner"),
            (member.id, "member"),
        ]

    def test_owner_adds_member_by_email(self, client_for, project, owner):
        newcomer = UserFactory(email="newcomer@example.com")
        res = client_for(owner).post(self.members_url(project), {"email": "NEWCOMER@example.com"})
        assert res.status_code == 201
        assert res.data["user"]["id"] == newcomer.id
        assert res.data["role"] == "member"

    def test_unknown_email(self, client_for, project, owner):
        res = client_for(owner).post(self.members_url(project), {"email": "ghost@example.com"})
        assert res.status_code == 400
        assert res.data["detail"] == {"email": ["No user with this email address."]}

    def test_already_member(self, client_for, project, owner, member):
        res = client_for(owner).post(self.members_url(project), {"email": member.email})
        assert res.status_code == 400

    def test_invalid_email(self, client_for, project, owner):
        assert client_for(owner).post(self.members_url(project), {"email": "nope"}).status_code == 400

    def test_member_cannot_add(self, client_for, project, member, outsider):
        res = client_for(member).post(self.members_url(project), {"email": outsider.email})
        assert res.status_code == 403

    def test_non_member_gets_404(self, client_for, project, outsider):
        assert client_for(outsider).get(self.members_url(project)).status_code == 404

    def test_owner_removes_member_and_their_tasks_are_unassigned(self, client_for, project, owner, member):
        task = TaskFactory(project=project, assignee=member)
        res = client_for(owner).delete(f"{self.members_url(project)}{member.id}/")
        assert res.status_code == 204
        assert not ProjectMember.objects.filter(project=project, user=member).exists()
        task.refresh_from_db()
        assert task.assignee is None

    def test_member_can_leave(self, client_for, project, member):
        assert client_for(member).delete(f"{self.members_url(project)}{member.id}/").status_code == 204
        assert client_for(member).get(detail(project)).status_code == 404

    def test_member_cannot_remove_others(self, client_for, project, member):
        other = UserFactory()
        add_member(project, other)
        res = client_for(member).delete(f"{self.members_url(project)}{other.id}/")
        assert res.status_code == 403

    def test_owner_cannot_be_removed(self, client_for, project, owner):
        res = client_for(owner).delete(f"{self.members_url(project)}{owner.id}/")
        assert res.status_code == 400

    def test_removing_non_member_is_404(self, client_for, project, owner, outsider):
        assert client_for(owner).delete(f"{self.members_url(project)}{outsider.id}/").status_code == 404

    def test_non_member_cannot_remove(self, client_for, project, member, outsider):
        assert client_for(outsider).delete(f"{self.members_url(project)}{member.id}/").status_code == 404


class TestStats:
    def test_stats(self, client_for, project, owner, member):
        today = timezone.localdate()
        TaskFactory(
            project=project, status="todo", priority="high", assignee=member, due_date=today - timedelta(1)
        )
        TaskFactory(project=project, status="in_progress", priority="high", assignee=member)
        TaskFactory(
            project=project, status="done", priority="low", assignee=owner, due_date=today - timedelta(5)
        )
        TaskFactory(project=project, status="todo", priority="medium")
        TaskFactory(status="todo")  # another project: not counted

        res = client_for(member).get(f"{detail(project)}stats/")
        assert res.status_code == 200
        data = res.data
        assert data["total"] == 4
        assert data["by_status"] == {"todo": 2, "in_progress": 1, "done": 1}
        assert data["by_priority"] == {"low": 1, "medium": 1, "high": 2}
        assert data["overdue"] == 1  # the done task is not overdue
        assert data["unassigned"] == 1
        per_member = {m["user"]["id"]: m for m in data["per_member"]}
        assert (per_member[member.id]["total"], per_member[member.id]["open"]) == (2, 2)
        assert (per_member[owner.id]["total"], per_member[owner.id]["done"]) == (1, 1)

    def test_empty_project(self, client_for, project, owner):
        data = client_for(owner).get(f"{detail(project)}stats/").data
        assert data["total"] == 0
        assert data["by_status"] == {s: 0 for s in Task.Status.values}

    def test_non_member_gets_404(self, client_for, project, outsider):
        assert client_for(outsider).get(f"{detail(project)}stats/").status_code == 404
