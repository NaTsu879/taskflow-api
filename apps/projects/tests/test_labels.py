import pytest

from apps.projects.models import Label
from conftest import LabelFactory, ProjectFactory

pytestmark = pytest.mark.django_db


def labels_url(project):
    return f"/api/v1/projects/{project.id}/labels/"


def label_url(label):
    return f"/api/v1/labels/{label.id}/"


class TestProjectLabels:
    def test_member_can_create_and_list(self, client_for, project, member):
        client = client_for(member)
        res = client.post(labels_url(project), {"name": "bug", "color": "#e5484d"})
        assert res.status_code == 201
        assert res.data == {"id": res.data["id"], "project": project.id, "name": "bug", "color": "#e5484d"}
        assert [lbl["name"] for lbl in client.get(labels_url(project)).data] == ["bug"]

    def test_same_name_in_two_projects_is_fine(self, client_for, project, owner):
        LabelFactory(project=ProjectFactory(owner=owner), name="bug")
        assert client_for(owner).post(labels_url(project), {"name": "bug"}).status_code == 201

    def test_duplicate_name_in_project(self, client_for, project, owner):
        LabelFactory(project=project, name="bug")
        res = client_for(owner).post(labels_url(project), {"name": "BUG"})
        assert res.status_code == 400
        assert "name" in res.data["detail"]

    def test_invalid_colour(self, client_for, project, owner):
        res = client_for(owner).post(labels_url(project), {"name": "x", "color": "red"})
        assert res.status_code == 400
        assert "color" in res.data["detail"]

    def test_non_member_gets_404(self, client_for, project, outsider):
        assert client_for(outsider).get(labels_url(project)).status_code == 404
        assert client_for(outsider).post(labels_url(project), {"name": "x"}).status_code == 404


class TestLabelDetail:
    def test_owner_can_update_and_delete(self, client_for, project, owner):
        label = LabelFactory(project=project, name="bug")
        client = client_for(owner)
        res = client.patch(label_url(label), {"name": "defect", "color": "#000000"})
        assert res.status_code == 200
        assert res.data["name"] == "defect"
        assert client.delete(label_url(label)).status_code == 204
        assert not Label.objects.filter(pk=label.pk).exists()

    def test_rename_to_existing_name(self, client_for, project, owner):
        LabelFactory(project=project, name="bug")
        label = LabelFactory(project=project, name="feature")
        assert client_for(owner).patch(label_url(label), {"name": "bug"}).status_code == 400
        # Keeping its own name is not a clash.
        assert client_for(owner).patch(label_url(label), {"name": "feature"}).status_code == 200

    def test_member_can_read_but_not_change(self, client_for, project, member):
        label = LabelFactory(project=project)
        client = client_for(member)
        assert client.get(label_url(label)).status_code == 200
        assert client.patch(label_url(label), {"name": "x"}).status_code == 403
        assert client.delete(label_url(label)).status_code == 403

    def test_non_member_gets_404(self, client_for, project, outsider):
        label = LabelFactory(project=project)
        assert client_for(outsider).get(label_url(label)).status_code == 404
        assert client_for(outsider).delete(label_url(label)).status_code == 404
