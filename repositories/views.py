import logging

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.generic import CreateView, DetailView, ListView

from .forms import RepositoryForm
from .models import Repository

logger = logging.getLogger(__name__)


class RepositoryCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    form_class = RepositoryForm
    template_name = 'repositories/repository_form.html'

    def test_func(self):
        # Regular users create their own repositories; admins create official ones
        return not self.request.user.is_admin()

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['owner'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        full_name = self.object.full_name()
        messages.success(self.request, f'Repository {full_name} was created.')
        logger.info(
            'Repository %s created',
            full_name,
            extra={
                'user': self.request.user.username,
                'repository': full_name,
                'visibility': self.object.visibility,
            },
        )
        return response


class RepositoryListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    template_name = 'repositories/repository_list.html'
    context_object_name = 'repositories'

    def get_queryset(self):
        return (
            Repository.objects.filter(owner=self.request.user)
            .select_related('owner')
            .order_by('-updated_at')
        )

    def test_func(self):
        # Admins don't have their own repositories; they manage official ones.
        return not self.request.user.is_admin()


class RepositoryDetailView(DetailView):
    template_name = 'repositories/repository_detail.html'
    context_object_name = 'repository'

    def get_object(self, queryset=None):
        repository = get_object_or_404(
            Repository.objects.select_related('owner'),
            owner__username=self.kwargs['username'],
            name=self.kwargs['name'],
            is_official=False,
        )
        if not repository.is_visible_to(self.request.user):
            raise Http404
        return repository
