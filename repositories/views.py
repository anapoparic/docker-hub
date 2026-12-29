from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.generic import CreateView, DetailView, ListView

from .forms import OfficialRepositoryForm, RepositoryForm
from .models import Repository


class RepositoryCreateView(LoginRequiredMixin, CreateView):
    """Users create their own repositories, admins create official ones."""

    template_name = 'repositories/repository_form.html'

    def get_form_class(self):
        if self.request.user.is_admin():
            return OfficialRepositoryForm
        return RepositoryForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not self.request.user.is_admin():
            kwargs['owner'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Repository {self.object.full_name()} was created.')
        return response


class RepositoryListView(LoginRequiredMixin, ListView):
    """Users see their own repositories, admins all official ones."""

    template_name = 'repositories/repository_list.html'
    context_object_name = 'repositories'

    def get_queryset(self):
        if self.request.user.is_admin():
            # Official repositories have no owner; every admin manages all of them
            repositories = Repository.objects.filter(is_official=True)
        else:
            repositories = Repository.objects.filter(owner=self.request.user)
        return repositories.select_related('owner').order_by('-updated_at')


class OfficialRepositoryListView(ListView):
    """Official repositories for everyone, also without logging in."""

    template_name = 'repositories/official_list.html'
    context_object_name = 'repositories'

    def get_queryset(self):
        return Repository.objects.filter(is_official=True).order_by('name')


class RepositoryDetailView(DetailView):
    template_name = 'repositories/repository_detail.html'
    context_object_name = 'repository'

    def get_object(self, queryset=None):
        repositories = Repository.objects.select_related('owner')
        if 'username' in self.kwargs:
            repository = get_object_or_404(
                repositories,
                owner__username=self.kwargs['username'],
                name=self.kwargs['name'],
                is_official=False,
            )
        else:
            # /repositories/_/<name>/
            repository = get_object_or_404(repositories, name=self.kwargs['name'], is_official=True)
        if not repository.is_visible_to(self.request.user):
            raise Http404
        return repository
