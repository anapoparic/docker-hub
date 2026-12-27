import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q

from .validators import docker_name_validator


class Role(models.TextChoices):
    SUPERADMIN = 'SUPERADMIN', 'Superadmin'
    ADMIN = 'ADMIN', 'Admin'
    USER = 'USER', 'User'


class Badge(models.TextChoices):
    NONE = 'NONE', 'None'
    VERIFIED_PUBLISHER = 'VERIFIED_PUBLISHER', 'Verified Publisher'
    SPONSORED_OSS = 'SPONSORED_OSS', 'Sponsored OSS'


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(
        'username',
        max_length=150,
        unique=True,
        validators=[docker_name_validator],
        help_text=(
            'Lowercase letters, digits and . _ - (e.g. ana-p). Used in your repository names.'
        ),
        error_messages={'unique': 'A user with that username already exists.'},
    )
    email = models.EmailField('email address', unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)
    badge = models.CharField(max_length=20, choices=Badge.choices, default=Badge.NONE)
    must_change_password = models.BooleanField(default=False)

    class Meta(AbstractUser.Meta):
        constraints = [
            # Exactly one superadmin: the database rejects a second one.
            models.UniqueConstraint(
                fields=['role'],
                condition=Q(role=Role.SUPERADMIN),
                name='unique_superadmin',
            ),
            # Badges are given only to regular users.
            models.CheckConstraint(
                condition=Q(role=Role.USER) | Q(badge=Badge.NONE),
                name='badge_only_for_regular_users',
            ),
        ]

    def is_admin(self):
        return self.role in (Role.ADMIN, Role.SUPERADMIN)

    def is_super_admin(self):
        return self.role == Role.SUPERADMIN

    def change_password(self, new_password):
        self.set_password(new_password)
        self.must_change_password = False
        self.save(update_fields=['password', 'must_change_password'])
