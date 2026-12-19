from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """Sends a user who must change the password to the password change page.

    Until the password is changed, every other page (including /admin/) redirects there.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and user.must_change_password:
            allowed_paths = (
                reverse('accounts:password_change'),
                reverse('accounts:logout'),
            )
            static_prefix = '/' + settings.STATIC_URL.lstrip('/')
            if request.path not in allowed_paths and not request.path.startswith(static_prefix):
                return redirect('accounts:password_change')

        return self.get_response(request)
