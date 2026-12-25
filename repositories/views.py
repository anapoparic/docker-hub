from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView

from accounts.models import Role

from .forms import RepositoryForm


class RepositoryCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    form_class = RepositoryForm
    template_name = 'repositories/repository_form.html'
    success_url = reverse_lazy('home')

    def test_func(self):
        # Regular users create their own repositories; admins create official ones
        return self.request.user.role == Role.USER

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['owner'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Repository {self.object.full_name()} was created.')
        return response
