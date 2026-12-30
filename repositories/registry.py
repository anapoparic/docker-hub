"""Deletes the images of a repository from the registry.

Django calls the registry API directly with a token it signs itself. /token/ never gives
the delete action, so only Django can delete images.
"""

import json
import urllib.error
import urllib.request

from django.conf import settings

from registry_auth.tokens import issue_token

# Without these, the registry answers with the digest of an older manifest format
MANIFEST_TYPES = ', '.join(
    [
        'application/vnd.oci.image.index.v1+json',
        'application/vnd.oci.image.manifest.v1+json',
        'application/vnd.docker.distribution.manifest.list.v2+json',
        'application/vnd.docker.distribution.manifest.v2+json',
    ]
)
TIMEOUT = 10  # seconds


class RegistryUnavailable(Exception):
    """The images couldn't be deleted, so the repository is kept."""


def delete_images(full_name, username):
    """Deletes all tagged images of the repository. Returns how many images were deleted."""
    if not settings.REGISTRY_URL:
        return 0
    token = issue_token(
        username, [{'type': 'repository', 'name': full_name, 'actions': ['pull', 'delete']}]
    )

    tags = get_tags(full_name, token)
    # Several tags can point to the same image; deleting the image removes all of them
    digests = {get_digest(full_name, tag, token) for tag in tags}
    for digest in digests:
        try:
            request(f'/v2/{full_name}/manifests/{digest}', token, method='DELETE')
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise RegistryUnavailable(f'DELETE {digest}: {error.code}') from error
    return len(digests)


def get_tags(full_name, token):
    try:
        with request(f'/v2/{full_name}/tags/list', token) as response:
            return json.load(response).get('tags') or []
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return []  # nothing was ever pushed
        raise RegistryUnavailable(f'tags/list: {error.code}') from error


def get_digest(full_name, tag, token):
    try:
        with request(
            f'/v2/{full_name}/manifests/{tag}', token, method='HEAD', accept=MANIFEST_TYPES
        ) as response:
            return response.headers['Docker-Content-Digest']
    except urllib.error.HTTPError as error:
        raise RegistryUnavailable(f'manifest {tag}: {error.code}') from error


def request(path, token, method='GET', accept=None):
    headers = {'Authorization': f'Bearer {token}'}
    if accept:
        headers['Accept'] = accept
    req = urllib.request.Request(settings.REGISTRY_URL + path, headers=headers, method=method)
    try:
        return urllib.request.urlopen(req, timeout=TIMEOUT)
    except urllib.error.HTTPError:
        raise
    except OSError as error:  # connection refused, timeout, unknown host
        raise RegistryUnavailable(str(error)) from error
