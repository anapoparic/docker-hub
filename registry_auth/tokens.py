import time
import uuid

import jwt
from django.conf import settings

from .keys import key_id, load_private_key


def issue_token(subject, access):
    """Signs a registry token.

    `subject` is the username (empty for anonymous pulls). `access` is a list like
    [{'type': 'repository', 'name': 'ana/web', 'actions': ['pull', 'push']}].
    """
    private_key = load_private_key()
    now = int(time.time())
    claims = {
        'iss': settings.REGISTRY_TOKEN_ISSUER,
        'sub': subject,
        'aud': settings.REGISTRY_TOKEN_SERVICE,
        'iat': now,
        'nbf': now,
        'exp': now + settings.REGISTRY_TOKEN_EXPIRATION,
        'jti': uuid.uuid4().hex,
        'access': access,
    }
    headers = {'kid': key_id(private_key.public_key())}
    return jwt.encode(claims, private_key, algorithm='RS256', headers=headers)
