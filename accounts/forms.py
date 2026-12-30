from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Role, User


class RegistrationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        # first_name and last_name are optional (blank=True in AbstractUser).
        fields = ('username', 'email', 'first_name', 'last_name')

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('A user with that email already exists.')
        return email

    def clean_username(self):
        self.cleaned_data['username'] = self.cleaned_data['username'].lower()
        return super().clean_username()


class AdminCreationForm(RegistrationForm):
    """Used by the superadmin. The new admin changes the temporary password on the first login."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.role = Role.ADMIN
        self.instance.must_change_password = True
        self.fields['password1'].label = 'Temporary password'
        self.fields['password2'].label = 'Temporary password confirmation'
