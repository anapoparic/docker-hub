from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class CaseInsensitiveModelBackend(ModelBackend):
    """ModelBackend that matches the username regardless of letter case, like registration."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if username is None or password is None:
            return None

        try:
            user = User._default_manager.get(username__iexact=username)
        except User.DoesNotExist:
            # Same timing as a wrong password, so it doesn't reveal which usernames exist.
            User().set_password(password)
            return None
        except User.MultipleObjectsReturned:
            # Old data with e.g. "ana" and "Ana": fall back to an exact match.
            return super().authenticate(request, username=username, password=password, **kwargs)

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
