import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.projects.models import Label, Project
from apps.tasks.models import Comment, Task

pytestmark = pytest.mark.django_db


class TestErrorFormat:
    def test_unknown_url_is_json_404(self, client):
        res = client.get("/nope/")
        assert res.status_code == 404
        assert res.json() == {"error": "not_found", "detail": "Not found."}

    def test_malformed_json_is_parse_error(self, client_for, owner):
        res = client_for(owner).post("/api/v1/projects/", "{bad json", content_type="application/json")
        assert res.status_code == 400
        assert res.data["error"] == "parse_error"


class TestThrottling:
    def test_anonymous_users_are_limited_to_20_per_minute(self, api_client):
        codes = [api_client.post("/api/v1/auth/login/", {}).status_code for _ in range(21)]
        assert codes[:20] == [400] * 20
        assert codes[20] == 429
        res = api_client.post("/api/v1/auth/login/", {})
        assert res.data["error"] == "throttled"


class TestDocs:
    @pytest.mark.parametrize("url", ["/api/docs/", "/api/redoc/", "/api/schema/"])
    def test_docs_are_public(self, client, url):
        assert client.get(url).status_code == 200

    def test_root_redirects_to_docs(self, client):
        res = client.get("/")
        assert res.status_code == 302
        assert res["Location"] == "/api/docs/"


class TestSeedDemo:
    def test_creates_demo_data_once(self, capsys):
        call_command("seed_demo")
        assert User.objects.filter(email__endswith="@taskflow.dev").count() == 5
        assert set(Project.objects.values_list("name", flat=True)) == {
            "Company Website Redesign",
            "Mobile App v2",
            "Office IT Setup",
        }
        assert Task.objects.count() == 60
        assert Label.objects.count() == 15
        assert Comment.objects.exists()
        assert Task.objects.filter(status="done", completed_at__isnull=True).count() == 0
        alice = User.objects.get(email="alice@taskflow.dev")
        assert alice.check_password("Demo@1234")

        call_command("seed_demo")  # second run is a no-op
        assert Task.objects.count() == 60
        assert "already exists" in capsys.readouterr().out

    def test_reset_recreates(self):
        call_command("seed_demo")
        first_alice = User.objects.get(email="alice@taskflow.dev").pk
        call_command("seed_demo", reset=True)
        assert User.objects.get(email="alice@taskflow.dev").pk != first_alice
        assert Project.objects.count() == 3
        assert Task.objects.count() == 60

    def test_demo_login_works(self, api_client):
        call_command("seed_demo")
        res = api_client.post("/api/v1/auth/login/", {"email": "alice@taskflow.dev", "password": "Demo@1234"})
        assert res.status_code == 200
