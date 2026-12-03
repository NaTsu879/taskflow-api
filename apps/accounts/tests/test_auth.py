from datetime import timedelta

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from conftest import PASSWORD, UserFactory

pytestmark = pytest.mark.django_db

REGISTER = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"
CHANGE_PASSWORD = "/api/v1/auth/change-password/"


def login(client, email, password=PASSWORD):
    return client.post(LOGIN, {"email": email, "password": password})


def bearer(client, access):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


class TestRegister:
    def test_register_returns_user_and_working_tokens(self, api_client):
        res = api_client.post(
            REGISTER, {"email": "New@Example.com", "name": "New Person", "password": PASSWORD}
        )
        assert res.status_code == 201
        assert res.data["user"]["email"] == "new@example.com"
        assert "password" not in res.data["user"]
        assert bearer(api_client, res.data["access"]).get(ME).data["name"] == "New Person"

    def test_duplicate_email_is_rejected_case_insensitively(self, api_client):
        UserFactory(email="taken@example.com")
        res = api_client.post(REGISTER, {"email": "TAKEN@example.com", "name": "X", "password": PASSWORD})
        assert res.status_code == 400
        assert res.data["error"] == "validation_error"
        assert "email" in res.data["detail"]

    def test_weak_password_is_rejected(self, api_client):
        res = api_client.post(REGISTER, {"email": "a@example.com", "name": "A", "password": "123"})
        assert res.status_code == 400
        assert "password" in res.data["detail"]

    def test_missing_fields(self, api_client):
        res = api_client.post(REGISTER, {})
        assert res.status_code == 400
        assert set(res.data["detail"]) == {"email", "name", "password"}


class TestLoginAndTokens:
    def test_login_returns_token_pair(self, api_client):
        user = UserFactory()
        res = login(api_client, user.email)
        assert res.status_code == 200
        assert {"access", "refresh"} <= set(res.data)

    def test_wrong_password_is_401_in_error_format(self, api_client):
        user = UserFactory()
        res = login(api_client, user.email, "wrong-password")
        assert res.status_code == 401
        assert res.data["error"] == "authentication_failed"
        assert isinstance(res.data["detail"], str)

    def test_refresh_rotates_and_blacklists_old_token(self, api_client):
        user = UserFactory()
        refresh = login(api_client, user.email).data["refresh"]

        res = api_client.post(REFRESH, {"refresh": refresh})
        assert res.status_code == 200
        assert res.data["refresh"] != refresh

        reused = api_client.post(REFRESH, {"refresh": refresh})
        assert reused.status_code == 401
        assert reused.data["error"] == "token_not_valid"

    def test_missing_token_is_401(self, api_client):
        res = api_client.get(ME)
        assert res.status_code == 401
        assert res.data == {
            "error": "not_authenticated",
            "detail": "Authentication credentials were not provided.",
        }

    def test_expired_access_token_is_401(self, api_client):
        token = AccessToken.for_user(UserFactory())
        token.set_exp(lifetime=-timedelta(seconds=1))
        res = bearer(api_client, str(token)).get(ME)
        assert res.status_code == 401
        assert res.data["error"] == "token_not_valid"

    def test_garbage_token_is_401(self, api_client):
        assert bearer(api_client, "not-a-jwt").get(ME).status_code == 401


class TestLogout:
    def test_logout_blacklists_refresh_token(self, api_client):
        user = UserFactory()
        tokens = login(api_client, user.email).data
        res = bearer(api_client, tokens["access"]).post(LOGOUT, {"refresh": tokens["refresh"]})
        assert res.status_code == 204
        assert api_client.post(REFRESH, {"refresh": tokens["refresh"]}).status_code == 401

    def test_cannot_log_out_someone_elses_token(self, api_client):
        alice, bob = UserFactory(), UserFactory()
        bob_refresh = login(api_client, bob.email).data["refresh"]
        alice_access = login(api_client, alice.email).data["access"]
        res = bearer(api_client, alice_access).post(LOGOUT, {"refresh": bob_refresh})
        assert res.status_code == 400
        assert "refresh" in res.data["detail"]

    def test_invalid_refresh_token(self, client_for):
        res = client_for(UserFactory()).post(LOGOUT, {"refresh": "nope"})
        assert res.status_code == 400

    def test_requires_authentication(self, api_client):
        assert api_client.post(LOGOUT, {"refresh": "x"}).status_code == 401


class TestMe:
    def test_get_and_patch_name(self, client_for):
        user = UserFactory(name="Old")
        client = client_for(user)
        assert client.get(ME).data["email"] == user.email
        res = client.patch(ME, {"name": "New", "email": "hacker@example.com"})
        assert res.status_code == 200
        user.refresh_from_db()
        assert user.name == "New"
        assert user.email != "hacker@example.com"  # email is read-only


class TestChangePassword:
    def test_wrong_current_password(self, client_for):
        res = client_for(UserFactory()).post(
            CHANGE_PASSWORD, {"old_password": "wrong", "new_password": "An0ther-Str0ng!"}
        )
        assert res.status_code == 400
        assert "old_password" in res.data["detail"]

    def test_weak_new_password(self, client_for):
        res = client_for(UserFactory()).post(
            CHANGE_PASSWORD, {"old_password": PASSWORD, "new_password": "abc"}
        )
        assert res.status_code == 400
        assert "new_password" in res.data["detail"]

    def test_change_password_revokes_refresh_tokens(self, api_client):
        user = UserFactory()
        tokens = login(api_client, user.email).data
        res = bearer(api_client, tokens["access"]).post(
            CHANGE_PASSWORD, {"old_password": PASSWORD, "new_password": "An0ther-Str0ng!"}
        )
        assert res.status_code == 204
        api_client.credentials()
        assert api_client.post(REFRESH, {"refresh": tokens["refresh"]}).status_code == 401
        assert login(api_client, user.email).status_code == 401
        assert login(api_client, user.email, "An0ther-Str0ng!").status_code == 200


class TestUserModel:
    def test_create_user_requires_email(self):
        with pytest.raises(ValueError):
            User.objects.create_user(email="", password="x")

    def test_create_superuser(self):
        admin = User.objects.create_superuser(email="Admin@Example.com", password="x", name="Admin")
        assert admin.is_staff and admin.is_superuser
        assert admin.email == "admin@example.com"
        assert str(admin) == "Admin <admin@example.com>"
