import json
import logging

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, ListView

from accounts.permissions import AdminRequiredMixin, RegularUserRequiredMixin

from .forms import OfficialRepositoryForm, RepositoryForm
from .models import Repository, Tag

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
        repository_created(self.request, self.object)
        return response


class OfficialRepositoryCreateView(AdminRequiredMixin, CreateView):
    form_class = OfficialRepositoryForm
    template_name = 'repositories/official_form.html'

    def form_valid(self, form):
        response = super().form_valid(form)
        repository_created(self.request, self.object)
        return response


def repository_created(request, repository):
    full_name = repository.full_name()
    messages.success(request, f'Repository {full_name} was created.')
    logger.info(
        'Repository %s created',
        full_name,
        extra={
            'user': request.user.username,
            'repository': full_name,
            'visibility': repository.visibility,
        },
    )


class RepositoryListView(RegularUserRequiredMixin, ListView):
    template_name = 'repositories/repository_list.html'
    context_object_name = 'repositories'

    def get_queryset(self):
        return (
            Repository.objects.filter(owner=self.request.user)
            .select_related('owner')
            .order_by('-updated_at')
        )


class OfficialRepositoryListView(ListView):
    """Official repositories for everyone, also without logging in. Admins create them here."""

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

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Newest first (Tag.Meta.ordering); pushed_by in the same query
        context['tags'] = self.object.tags.select_related('pushed_by')
        return context


# The registry isn't a browser and has no CSRF token.
# nginx blocks this URL from outside; only the registry calls it, directly on web:8000.
@csrf_exempt
@require_POST
def registry_notifications(request):
    """Receives registry events after each push and saves the pushed tags.

    https://distribution.github.io/distribution/about/notifications/
    """
    try:
        events = json.loads(request.body)['events']
    except (ValueError, KeyError, TypeError):
        return HttpResponseBadRequest('Expected a JSON envelope with events')

    for event in events:
        save_pushed_tag(event)
    # Anything other than 2xx makes the registry send the same events again
    return HttpResponse()


def save_pushed_tag(event):
    target = event.get('target') or {}
    # Only a pushed manifest with a tag is a new tag; e.g. manifests pushed by digest have none
    if event.get('action') != 'push' or not target.get('tag'):
        return

    repository = Repository.objects.by_full_name(target.get('repository', ''))
    if repository is None:
        return

    username = (event.get('actor') or {}).get('name', '')
    tag, created = Tag.objects.update_or_create(
        repository=repository,
        name=target['tag'],
        defaults={
            'digest': target.get('digest', ''),
            'pushed_at': parse_datetime(event.get('timestamp', '')) or timezone.now(),
            'pushed_by': get_user_model().objects.filter(username=username).first(),
        },
    )
    # A push counts as a change, so the repository moves to the top of "My repositories"
    repository.save(update_fields=['updated_at'])
    logger.info(
        'Tag %s %s by %s',
        tag,
        'pushed' if created else 'updated',
        username,
        extra={'user': username, 'repository': repository.full_name()},
    )
