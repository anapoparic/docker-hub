import logging

from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.views import PasswordChangeView
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView

from .forms import RegistrationForm
from .models import Role, User
from .permissions import AdminRequiredMixin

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


class UserListView(AdminRequiredMixin, ListView):
    """Regular users for admins, with search by username, email and name."""

    template_name = 'accounts/user_list.html'
    context_object_name = 'regular_users'  # "user" is already the logged-in user in templates
    paginate_by = 20

    def get_queryset(self):
        users = User.objects.filter(role=Role.USER).order_by('username')
        for word in self.request.GET.get('q', '').split():
            users = users.filter(
                Q(username__icontains=word)
                | Q(email__icontains=word)
                | Q(first_name__icontains=word)
                | Q(last_name__icontains=word)
            )
        return users
