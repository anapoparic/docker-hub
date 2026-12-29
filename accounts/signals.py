"""Logs logins, logouts and failed logins (also failed `docker login` through /token/)."""

import logging

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

logger = logging.getLogger(__name__)


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    logger.info('User %s logged in', user.username, extra={'user': user.username})


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    # user is None when someone who wasn't logged in opens logout
    if user is not None:
        logger.info('User %s logged out', user.username, extra={'user': user.username})


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request, **kwargs):
    # Only the username. Django hides the password in `credentials`, but it never belongs in logs.
    username = credentials.get('username', '')
    logger.warning('Failed login for %s', username, extra={'user': username})
