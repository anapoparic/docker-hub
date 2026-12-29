"""Access rules by role. Views use these mixins instead of writing their own checks."""

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from .models import Role


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Logged-out users are sent to login, logged-in users with another role get 403.

    A 403 instead of a redirect also avoids a redirect loop with the login page,
    which sends logged-in users straight back (redirect_authenticated_user=True).
    """

    allowed_roles = ()

    def test_func(self):
        return self.request.user.role in self.allowed_roles


class RegularUserRequiredMixin(RoleRequiredMixin):
    """Regular users only (own repositories, stars)."""

    allowed_roles = (Role.USER,)


class AdminRequiredMixin(RoleRequiredMixin):
    """Admins and the superadmin (official repositories, badges, analytics)."""

    allowed_roles = (Role.ADMIN, Role.SUPERADMIN)


class SuperAdminRequiredMixin(RoleRequiredMixin):
    """The superadmin only (adding admins)."""

    allowed_roles = (Role.SUPERADMIN,)
