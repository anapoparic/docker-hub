import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.urls import reverse

from accounts.validators import docker_name_validator


class Visibility(models.TextChoices):
    PUBLIC = 'PUBLIC', 'Public'
    PRIVATE = 'PRIVATE', 'Private'


class RepositoryQuerySet(models.QuerySet):
    def by_full_name(self, full_name):
        """'ana/web' is a user's repository, 'nginx' an official one. None if there is none."""
        namespace, _, name = full_name.rpartition('/')
        repositories = self.select_related('owner')
        if not namespace:
            return repositories.filter(is_official=True, name=name).first()
        if '/' in namespace:
            return None
        return repositories.filter(is_official=False, owner__username=namespace, name=name).first()


class Repository(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='repositories',
    )
    name = models.CharField(max_length=255, validators=[docker_name_validator])
    description = models.CharField(max_length=100, blank=True)
    visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.PUBLIC
    )
    is_official = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = RepositoryQuerySet.as_manager()

    class Meta:
        verbose_name_plural = 'repositories'
        constraints = [
            # A user can't have two repositories with the same name
            models.UniqueConstraint(
                fields=['owner', 'name'],
                condition=Q(is_official=False),
                name='unique_repository_name_per_owner',
            ),
            # Official repositories have no owner, so their names are unique globally
            models.UniqueConstraint(
                fields=['name'],
                condition=Q(is_official=True),
                name='unique_official_repository_name',
            ),
            # Official repositories have no owner; all others have one
            models.CheckConstraint(
                condition=Q(is_official=True, owner__isnull=True)
                | Q(is_official=False, owner__isnull=False),
                name='official_repository_has_no_owner',
            ),
            # Official repositories are always public, like Docker Official Images.
            models.CheckConstraint(
                condition=Q(is_official=False) | Q(visibility=Visibility.PUBLIC),
                name='official_repository_is_public',
            ),
        ]

    def __str__(self):
        return self.full_name()

    def full_name(self):
        if self.is_official:
            return self.name
        return f'{self.owner.username}/{self.name}'

    def is_visible_to(self, user):
        if self.visibility == Visibility.PUBLIC:
            return True
        return user.is_authenticated and self.owner_id == user.pk

    def can_be_managed_by(self, user):
        """Owners manage their repositories, admins the official ones."""
        if not user.is_authenticated:
            return False
        if self.is_official:
            return user.is_admin()
        return self.owner_id == user.pk

    def page_url(self, page):
        if self.is_official:
            return reverse(f'repositories:official_{page}', args=[self.name])
        return reverse(f'repositories:{page}', args=[self.owner.username, self.name])

    def get_absolute_url(self):
        return self.page_url('detail')

    def get_settings_url(self):
        return self.page_url('settings')

    def get_delete_url(self):
        return self.page_url('delete')


class Tag(models.Model):
    """An image tag. Created only by `docker push`, through a registry notification."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(Repository, on_delete=models.CASCADE, related_name='tags')
    name = models.CharField(max_length=128)
    digest = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    os = models.CharField(max_length=50, blank=True)
    architecture = models.CharField(max_length=50, blank=True)
    pushed_at = models.DateTimeField()
    pushed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pushed_tags',
    )

    class Meta:
        ordering = ['-pushed_at']
        constraints = [
            # Pushing the same tag again updates it instead of adding a second one
            models.UniqueConstraint(
                fields=['repository', 'name'], name='unique_tag_per_repository'
            ),
        ]

    def __str__(self):
        return f'{self.repository.full_name()}:{self.name}'
