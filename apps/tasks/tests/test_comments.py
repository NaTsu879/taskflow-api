import pytest

from apps.tasks.models import Comment
from conftest import CommentFactory, TaskFactory, UserFactory, add_member

pytestmark = pytest.mark.django_db


def comments_url(task):
    return f"/api/v1/tasks/{task.id}/comments/"


def comment_url(comment):
    return f"/api/v1/comments/{comment.id}/"


@pytest.fixture
def task(project):
    return TaskFactory(project=project)


class TestTaskComments:
    def test_member_can_comment_and_list(self, client_for, task, member):
        client = client_for(member)
        res = client.post(comments_url(task), {"body": "On it."})
        assert res.status_code == 201
        assert res.data["author"] == {"id": member.id, "name": member.name}
        assert res.data["task"] == task.id
        listing = client.get(comments_url(task)).data
        assert listing["count"] == 1
        assert listing["results"][0]["body"] == "On it."

    def test_empty_body(self, client_for, task, member):
        res = client_for(member).post(comments_url(task), {"body": "   "})
        assert res.status_code == 400
        assert "body" in res.data["detail"]

    def test_comments_are_in_chronological_order(self, client_for, task, member):
        first = CommentFactory(task=task, body="first")
        second = CommentFactory(task=task, body="second")
        res = client_for(member).get(comments_url(task))
        assert [c["id"] for c in res.data["results"]] == [first.id, second.id]

    def test_non_member_gets_404(self, client_for, task, outsider):
        assert client_for(outsider).get(comments_url(task)).status_code == 404
        assert client_for(outsider).post(comments_url(task), {"body": "hi"}).status_code == 404

    def test_list_has_no_n_plus_one(self, client_for, task, project, member, django_assert_max_num_queries):
        for _ in range(10):
            user = UserFactory()
            add_member(project, user)
            CommentFactory(task=task, author=user)
        # task lookup + count + comments joined with authors, plus one of slack
        with django_assert_max_num_queries(4):
            client_for(member).get(comments_url(task))


class TestCommentDetail:
    def test_author_can_edit_and_delete(self, client_for, task, member):
        comment = CommentFactory(task=task, author=member)
        client = client_for(member)
        res = client.patch(comment_url(comment), {"body": "Edited"})
        assert res.status_code == 200
        assert res.data["body"] == "Edited"
        assert client.delete(comment_url(comment)).status_code == 204
        assert not Comment.objects.filter(pk=comment.pk).exists()

    def test_other_member_cannot_edit_or_delete(self, client_for, task, owner, member):
        comment = CommentFactory(task=task, author=member)
        client = client_for(owner)  # even the project owner
        assert client.get(comment_url(comment)).status_code == 200
        assert client.patch(comment_url(comment), {"body": "x"}).status_code == 403
        assert client.delete(comment_url(comment)).status_code == 403

    def test_non_member_gets_404(self, client_for, task, member, outsider):
        comment = CommentFactory(task=task, author=member)
        assert client_for(outsider).patch(comment_url(comment), {"body": "x"}).status_code == 404
        assert str(comment).startswith("Comment")
