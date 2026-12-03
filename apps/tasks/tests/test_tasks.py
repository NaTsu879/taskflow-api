from datetime import date, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.tasks import services
from apps.tasks.models import Task
from conftest import LabelFactory, ProjectFactory, TaskFactory, UserFactory, add_member

pytestmark = pytest.mark.django_db


def tasks_url(project):
    return f"/api/v1/projects/{project.id}/tasks/"


def task_url(task):
    return f"/api/v1/tasks/{task.id}/"


MY_TASKS = "/api/v1/tasks/my/"


class TestCreateTask:
    def test_create_task_like_the_readme_example(self, client_for, project, owner, member):
        bug = LabelFactory(project=project, name="bug", color="#e5484d")
        res = client_for(owner).post(
            tasks_url(project),
            {
                "title": "Fix login button on mobile",
                "priority": "high",
                "due_date": "2026-12-10",
                "assignee_id": member.id,
                "label_ids": [bug.id],
            },
        )
        assert res.status_code == 201
        assert res.data["title"] == "Fix login button on mobile"
        assert res.data["status"] == "todo"
        assert res.data["priority"] == "high"
        assert res.data["due_date"] == "2026-12-10"
        assert res.data["assignee"] == {"id": member.id, "name": "Bob Karim"}
        assert res.data["labels"] == [{"id": bug.id, "name": "bug", "color": "#e5484d"}]
        assert res.data["created_by"]["id"] == owner.id
        assert res.data["completed_at"] is None
        assert "assignee_id" not in res.data and "label_ids" not in res.data

    def test_assignee_must_be_a_member(self, client_for, project, owner, outsider):
        res = client_for(owner).post(tasks_url(project), {"title": "x", "assignee_id": outsider.id})
        assert res.status_code == 400
        assert res.data == {
            "error": "validation_error",
            "detail": {"assignee_id": ["This user is not a member of the project."]},
        }

    def test_labels_must_belong_to_the_project(self, client_for, project, owner):
        foreign = LabelFactory()  # in another project
        res = client_for(owner).post(tasks_url(project), {"title": "x", "label_ids": [foreign.id]})
        assert res.status_code == 400
        assert "label_ids" in res.data["detail"]

    def test_nonexistent_assignee(self, client_for, project, owner):
        res = client_for(owner).post(tasks_url(project), {"title": "x", "assignee_id": 99999})
        assert res.status_code == 400
        assert "assignee_id" in res.data["detail"]

    @pytest.mark.parametrize("bad", ["10/12/2026", "2026-13-01", "tomorrow"])
    def test_bad_due_date_format(self, client_for, project, owner, bad):
        res = client_for(owner).post(tasks_url(project), {"title": "x", "due_date": bad})
        assert res.status_code == 400
        assert "due_date" in res.data["detail"]

    def test_invalid_choice(self, client_for, project, owner):
        res = client_for(owner).post(
            tasks_url(project), {"title": "x", "status": "blocked", "priority": "max"}
        )
        assert res.status_code == 400
        assert set(res.data["detail"]) == {"status", "priority"}

    def test_created_as_done_sets_completed_at(self, client_for, project, member):
        res = client_for(member).post(tasks_url(project), {"title": "x", "status": "done"})
        assert res.data["completed_at"] is not None

    def test_non_member_gets_404(self, client_for, project, outsider):
        assert client_for(outsider).post(tasks_url(project), {"title": "x"}).status_code == 404
        assert client_for(outsider).get(tasks_url(project)).status_code == 404

    def test_unauthenticated(self, api_client, project):
        assert api_client.get(tasks_url(project)).status_code == 401


class TestTaskDetail:
    def test_member_can_read_and_update(self, client_for, project, member):
        task = TaskFactory(project=project)
        client = client_for(member)
        assert client.get(task_url(task)).data["id"] == task.id
        res = client.patch(task_url(task), {"title": "Renamed", "assignee_id": member.id})
        assert res.status_code == 200
        assert res.data["title"] == "Renamed"
        assert res.data["assignee"]["id"] == member.id

    def test_unassign_with_null(self, client_for, project, member):
        task = TaskFactory(project=project, assignee=member)
        res = client_for(member).patch(task_url(task), {"assignee_id": None})
        assert res.data["assignee"] is None

    def test_update_assignee_must_be_member(self, client_for, project, member, outsider):
        task = TaskFactory(project=project)
        res = client_for(member).patch(task_url(task), {"assignee_id": outsider.id})
        assert res.status_code == 400

    def test_update_replaces_labels(self, client_for, project, member):
        a, b = LabelFactory(project=project), LabelFactory(project=project)
        task = TaskFactory(project=project)
        task.labels.set([a])
        res = client_for(member).patch(task_url(task), {"label_ids": [b.id]})
        assert [lbl["id"] for lbl in res.data["labels"]] == [b.id]
        res = client_for(member).patch(task_url(task), {"label_ids": []})
        assert res.data["labels"] == []

    def test_completed_at_follows_status(self, client_for, project, member):
        task = TaskFactory(project=project)
        client = client_for(member)

        done = client.patch(task_url(task), {"status": "done"}).data
        assert done["completed_at"] is not None

        # Saving again while done keeps the original completion time.
        again = client.patch(task_url(task), {"status": "done", "title": "Edited"}).data
        assert again["completed_at"] == done["completed_at"]

        reopened = client.patch(task_url(task), {"status": "in_progress"}).data
        assert reopened["completed_at"] is None

    def test_project_cannot_be_changed(self, client_for, project, owner):
        task = TaskFactory(project=project)
        other = ProjectFactory(owner=owner)
        client_for(owner).patch(task_url(task), {"project": other.id})
        task.refresh_from_db()
        assert task.project_id == project.id

    def test_non_member_gets_404(self, client_for, project, outsider):
        task = TaskFactory(project=project)
        client = client_for(outsider)
        assert client.get(task_url(task)).status_code == 404
        assert client.patch(task_url(task), {"title": "x"}).status_code == 404
        assert client.delete(task_url(task)).status_code == 404

    def test_member_who_did_not_create_cannot_delete(self, client_for, project, member):
        task = TaskFactory(project=project)  # created by the owner
        res = client_for(member).delete(task_url(task))
        assert res.status_code == 403
        assert res.data["error"] == "permission_denied"

    def test_creator_can_delete(self, client_for, project, member):
        task = TaskFactory(project=project, created_by=member)
        assert client_for(member).delete(task_url(task)).status_code == 204

    def test_owner_can_delete_any_task(self, client_for, project, owner, member):
        task = TaskFactory(project=project, created_by=member)
        assert client_for(owner).delete(task_url(task)).status_code == 204
        assert not Task.objects.filter(pk=task.pk).exists()

    def test_deleting_a_user_unassigns_their_tasks(self, project, member):
        task = TaskFactory(project=project, assignee=member)
        member.delete()
        task.refresh_from_db()
        assert task.assignee is None


class TestFilteringSearchOrdering:
    @pytest.fixture
    def data(self, project, owner, member):
        today = timezone.localdate()
        bug = LabelFactory(project=project, name="bug")
        t1 = TaskFactory(
            project=project,
            title="Login page",
            status="todo",
            priority="high",
            assignee=member,
            due_date=today - timedelta(days=2),
        )
        t1.labels.set([bug])
        t2 = TaskFactory(
            project=project,
            title="Signup form",
            description="login with google",
            status="in_progress",
            priority="low",
            assignee=owner,
            due_date=today + timedelta(days=5),
        )
        t3 = TaskFactory(
            project=project,
            title="Footer",
            status="done",
            priority="medium",
            due_date=today - timedelta(days=9),
        )
        return {"t1": t1, "t2": t2, "t3": t3}

    def ids(self, res):
        assert res.status_code == 200, res.data
        return {t["id"] for t in res.data["results"]}

    def test_status_and_priority(self, client_for, project, member, data):
        res = client_for(member).get(tasks_url(project), {"status": "todo", "priority": "high"})
        assert self.ids(res) == {data["t1"].id}

    def test_assignee_me_none_and_id(self, client_for, project, member, owner, data):
        client = client_for(member)
        assert self.ids(client.get(tasks_url(project), {"assignee": "me"})) == {data["t1"].id}
        assert self.ids(client.get(tasks_url(project), {"assignee": "none"})) == {data["t3"].id}
        assert self.ids(client.get(tasks_url(project), {"assignee": owner.id})) == {data["t2"].id}

    def test_bad_assignee_value(self, client_for, project, member, data):
        res = client_for(member).get(tasks_url(project), {"assignee": "bob"})
        assert res.status_code == 400
        assert res.data["error"] == "validation_error"

    def test_bad_choice_value(self, client_for, project, member, data):
        assert client_for(member).get(tasks_url(project), {"status": "nope"}).status_code == 400

    def test_label(self, client_for, project, member, data):
        assert self.ids(client_for(member).get(tasks_url(project), {"label": "BUG"})) == {data["t1"].id}

    def test_due_before_and_after(self, client_for, project, member, data):
        today = timezone.localdate()
        client = client_for(member)
        assert self.ids(client.get(tasks_url(project), {"due_before": today.isoformat()})) == {
            data["t1"].id,
            data["t3"].id,
        }
        assert self.ids(client.get(tasks_url(project), {"due_after": today.isoformat()})) == {data["t2"].id}

    def test_overdue(self, client_for, project, member, data):
        client = client_for(member)
        assert self.ids(client.get(tasks_url(project), {"overdue": "true"})) == {data["t1"].id}
        assert self.ids(client.get(tasks_url(project), {"overdue": "false"})) == {
            data["t2"].id,
            data["t3"].id,
        }

    def test_search_title_and_description(self, client_for, project, member, data):
        res = client_for(member).get(tasks_url(project), {"search": "login"})
        assert self.ids(res) == {data["t1"].id, data["t2"].id}

    def test_ordering_priority_by_meaning(self, client_for, project, member, data):
        res = client_for(member).get(tasks_url(project), {"ordering": "-priority,due_date"})
        assert [t["priority"] for t in res.data["results"]] == ["high", "medium", "low"]
        res = client_for(member).get(tasks_url(project), {"ordering": "status"})
        assert [t["status"] for t in res.data["results"]] == ["todo", "in_progress", "done"]

    def test_ordering_by_due_date(self, client_for, project, member, data):
        res = client_for(member).get(tasks_url(project), {"ordering": "due_date"})
        assert [t["id"] for t in res.data["results"]] == [data["t3"].id, data["t1"].id, data["t2"].id]

    def test_unknown_ordering_field_is_ignored(self, client_for, project, member, data):
        assert client_for(member).get(tasks_url(project), {"ordering": "password"}).status_code == 200

    def test_pagination_20_per_page(self, client_for, project, member):
        TaskFactory.create_batch(25, project=project)
        client = client_for(member)
        first = client.get(tasks_url(project)).data
        assert first["count"] == 25
        assert len(first["results"]) == 20
        assert first["next"] is not None
        second = client.get(tasks_url(project), {"page": 2}).data
        assert len(second["results"]) == 5

    def test_out_of_range_page_is_404(self, client_for, project, member):
        assert client_for(member).get(tasks_url(project), {"page": 9}).status_code == 404


class TestMyTasks:
    def test_lists_my_tasks_across_projects_only(self, client_for, project, member, owner):
        mine_here = TaskFactory(project=project, assignee=member)
        other_project = ProjectFactory(owner=owner)
        add_member(other_project, member)
        mine_there = TaskFactory(project=other_project, assignee=member)
        TaskFactory(project=project, assignee=owner)  # someone else's
        TaskFactory(project=project)  # unassigned

        res = client_for(member).get(MY_TASKS)
        assert res.status_code == 200
        assert {t["id"] for t in res.data["results"]} == {mine_here.id, mine_there.id}

    def test_filters_work_on_my_tasks(self, client_for, project, member):
        TaskFactory(project=project, assignee=member, status="done")
        todo = TaskFactory(project=project, assignee=member, status="todo")
        res = client_for(member).get(MY_TASKS, {"status": "todo"})
        assert [t["id"] for t in res.data["results"]] == [todo.id]


class TestQueryCounts:
    """List endpoints must run the same number of queries for 3 tasks or 15."""

    def _make(self, project, members, labels, n):
        for i in range(n):
            task = TaskFactory(project=project, assignee=members[i % len(members)])
            task.labels.set(labels[: (i % 3)])

    @pytest.mark.parametrize("url_kind", ["project", "my"])
    def test_task_lists_have_no_n_plus_one(
        self, client_for, project, owner, member, url_kind, django_assert_num_queries
    ):
        labels = [LabelFactory(project=project) for _ in range(3)]
        url = tasks_url(project) if url_kind == "project" else MY_TASKS
        client = client_for(member)

        self._make(project, [member], labels, 3)
        with CaptureQueriesContext(connection) as ctx:
            assert client.get(url).status_code == 200
        baseline = len(ctx.captured_queries)

        self._make(project, [member], labels, 12)
        with django_assert_num_queries(baseline):
            res = client.get(url)
        assert res.data["count"] == 15


class TestServices:
    def test_validate_assignee_allows_none(self, project):
        services.validate_assignee(project, None)

    def test_create_task_service_validates(self, project, owner):
        with pytest.raises(ValidationError):
            services.create_task(project=project, created_by=owner, title="x", assignee=UserFactory())

    def test_update_task_service(self, project, member):
        task = TaskFactory(project=project)
        services.update_task(task, status="done", due_date=date(2030, 1, 1))
        assert task.completed_at is not None
        assert str(task) == task.title
