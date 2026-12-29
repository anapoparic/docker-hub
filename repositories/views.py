import logging

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.generic import CreateView, DetailView, ListView

from accounts.permissions import RegularUserRequiredMixin

from .forms import RepositoryForm
from .models import Repository

logger = logging.getLogger(__name__)


class RepositoryCreateView(RegularUserRequiredMixin, CreateView):
    form_class = RepositoryForm
    template_name = 'repositories/repository_form.html'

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


class RepositoryListView(RegularUserRequiredMixin, ListView):
    template_name = 'repositories/repository_list.html'
    context_object_name = 'repositories'

    def get_queryset(self):
        return (
            Repository.objects.filter(owner=self.request.user)
            .select_related('owner')
            .order_by('-updated_at')
        )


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
