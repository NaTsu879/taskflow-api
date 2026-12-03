from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


def issue_tokens(user: User) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def logout(user: User, refresh_token: str) -> None:
    """Blacklist a refresh token. It must be valid and belong to the user logging out."""
    try:
        token = RefreshToken(refresh_token)
    except TokenError as exc:
        raise ValidationError({"refresh": [str(exc)]}) from exc
    if str(token.get("user_id")) != str(user.pk):
        raise ValidationError({"refresh": ["This token does not belong to you."]})
    token.blacklist()


def change_password(user: User, new_password: str) -> None:
    """Set a new password and sign the user out everywhere by blacklisting all their refresh tokens."""
    user.set_password(new_password)
    user.save(update_fields=["password"])
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)
