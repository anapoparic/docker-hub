"""Token endpoint that the Docker client calls for docker login, push and pull.

https://distribution.github.io/distribution/spec/auth/token/
"""

import base64
import binascii

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import AnonymousUser
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from repositories.models import Repository

from .tokens import issue_token

ALLOWED_ACTIONS = ('pull', 'push')


class InvalidCredentials(Exception):
    pass


# Docker isn't a browser and doesn't use the session cookie, so there is no CSRF token.
# A POST (OAuth form, sent by containerd) gets 405, and the client then retries with GET.
@csrf_exempt
@require_GET
def token(request):
    if request.GET.get('service', settings.REGISTRY_TOKEN_SERVICE) != (
        settings.REGISTRY_TOKEN_SERVICE
    ):
        return error_response(400, 'UNSUPPORTED', 'Unknown service.')

    try:
        user = authenticate_basic(request)
    except InvalidCredentials:
        return error_response(401, 'UNAUTHORIZED', 'Incorrect username or password.')

    if user is not None and user.must_change_password:
        return error_response(
            401, 'UNAUTHORIZED', 'Change your password on the website before using Docker.'
        )

    # Requests the user isn't allowed are left out of the token, not rejected here.
    # The registry then answers with "denied" for that repository.
    access = []
    for scope in request.GET.getlist('scope'):
        entry = parse_scope(scope)
        if entry is None:
            continue
        actions = granted_actions(user, entry['name'], entry['actions'])
        if actions:
            access.append({'type': 'repository', 'name': entry['name'], 'actions': actions})

    signed = issue_token(user.username if user else '', access)
    return JsonResponse(
        {
            'token': signed,
            'access_token': signed,
            'expires_in': settings.REGISTRY_TOKEN_EXPIRATION,
        }
    )


def authenticate_basic(request):
    """Returns the user from the Basic auth header, or None for an anonymous request."""
    header = request.META.get('HTTP_AUTHORIZATION', '')
    if not header:
        return None
    method, _, encoded = header.partition(' ')
    if method.lower() != 'basic':
        raise InvalidCredentials
    try:
        username, separator, password = base64.b64decode(encoded).decode().partition(':')
    except (binascii.Error, UnicodeDecodeError):
        raise InvalidCredentials
    if not separator:
        raise InvalidCredentials
    user = authenticate(request, username=username, password=password)
    if user is None:
        raise InvalidCredentials
    return user


def parse_scope(scope):
    """Parses 'repository:ana/web:pull,push'. Returns None for anything else."""
    parts = scope.split(':')
    if len(parts) != 3 or parts[0] != 'repository' or not parts[1]:
        return None
    return {'name': parts[1], 'actions': parts[2].split(',')}


def granted_actions(user, full_name, requested):
    repository = find_repository(full_name)
    if repository is None:
        return []

    if repository.is_official:
        can_push = user is not None and user.is_admin()
    else:
        can_push = user is not None and repository.owner_id == user.pk
    can_pull = can_push or repository.is_visible_to(user or AnonymousUser())

    allowed = {'pull': can_pull, 'push': can_push}
    return [action for action in ALLOWED_ACTIONS if action in requested and allowed[action]]


def find_repository(full_name):
    """'ana/web' is a user's repository, 'nginx' an official one."""
    namespace, _, name = full_name.rpartition('/')
    repositories = Repository.objects.select_related('owner')
    if not namespace:
        return repositories.filter(is_official=True, name=name).first()
    if '/' in namespace:
        return None
    return repositories.filter(is_official=False, owner__username=namespace, name=name).first()


def error_response(status, code, message):
    response = JsonResponse({'errors': [{'code': code, 'message': message}]}, status=status)
    if status == 401:
        response['WWW-Authenticate'] = 'Basic realm="Docker Hub"'
    return response
