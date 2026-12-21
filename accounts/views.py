from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.views import PasswordChangeView
from django.shortcuts import redirect
from django.urls import reverse_lazy


class ChangePasswordView(PasswordChangeView):
    """Django's password change form, saved through User.change_password()."""

    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('home')

    def form_valid(self, form):
        # User.change_password() sets the password and clears must_change_password,
        # so the flag is cleared in one place only.
        form.user.change_password(form.cleaned_data['new_password1'])
        # Keeps the user logged in after the password hash changes.
        update_session_auth_hash(self.request, form.user)
        return redirect(self.get_success_url())
