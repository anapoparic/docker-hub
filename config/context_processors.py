from django.conf import settings


def registry(request):
    """Makes the registry address available in every template."""
    return {'registry_host': settings.REGISTRY_HOST}
