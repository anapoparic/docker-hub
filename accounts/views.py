import logging

from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.views import PasswordChangeView
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView

from .forms import AdminCreationForm, RegistrationForm
from .models import Role, User
from .permissions import SuperAdminRequiredMixin

logger = logging.getLogger(__name__)


class ChangePasswordView(PasswordChangeView):
    """Django's password change form, saved through User.change_password()."""

    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('home')

    def form_valid(self, form):
        # User.change_password() sets the password and clears must_change_password,
        # so the flag is cleared in one place only.
        form.user.change_password(form.cleaned_data['new_password1'])
        logger.info(
            'User %s changed their password',
            form.user.username,
            extra={'user': form.user.username},
        )
        # Keeps the user logged in after the password hash changes.
        update_session_auth_hash(self.request, form.user)
        return redirect(self.get_success_url())


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = 'accounts/register.html'
    success_url = reverse_lazy('home')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('home')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        logger.info('User %s signed up', self.object.username, extra={'user': self.object.username})
        login(self.request, self.object)
        return response


class AdminListView(SuperAdminRequiredMixin, ListView):
    template_name = 'accounts/admin_list.html'
    context_object_name = 'admins'

    def get_queryset(self):
        return User.objects.filter(role=Role.ADMIN).order_by('username')


class AdminCreateView(SuperAdminRequiredMixin, CreateView):
    form_class = AdminCreationForm
    template_name = 'accounts/admin_form.html'
    success_url = reverse_lazy('accounts:admin_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        username = self.object.username
        messages.success(
            self.request,
            f'Administrator {username} was added. '
            'They must change the temporary password on the first login.',
        )
        logger.info(
            'Admin %s added by %s',
            username,
            self.request.user.username,
            extra={'user': self.request.user.username, 'admin': username},
        )
        return response
