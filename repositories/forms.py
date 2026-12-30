from django import forms

from .models import Repository, Visibility


class RepositoryForm(forms.ModelForm):
    class Meta:
        model = Repository
        fields = ('name', 'description', 'visibility')
        widgets = {
            'visibility': forms.RadioSelect,
        }
        help_texts = {
            'name': 'Lowercase letters, digits and . _ - (e.g. my-app).',
        }

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.owner = owner
        self.fields['visibility'].initial = Visibility.PUBLIC

    def clean_name(self):
        name = self.cleaned_data['name'].lower()
        duplicate = Repository.objects.filter(
            owner=self.instance.owner, name=name, is_official=False
        ).exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise forms.ValidationError('You already have a repository with this name.')
        return name


class OfficialRepositoryForm(forms.ModelForm):
    """Created by admins. No owner, always public, the name is unique among official ones."""

    class Meta:
        model = Repository
        fields = ('name', 'description')
        help_texts = {
            'name': 'Lowercase letters, digits and . _ - (e.g. nginx). Pulled as just the name.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.is_official = True
        self.instance.owner = None
        self.instance.visibility = Visibility.PUBLIC

    def clean_name(self):
        name = self.cleaned_data['name'].lower()
        duplicate = Repository.objects.filter(name=name, is_official=True).exclude(
            pk=self.instance.pk
        )
        if duplicate.exists():
            raise forms.ValidationError('An official repository with this name already exists.')
        return name


class RepositorySettingsForm(forms.ModelForm):
    """The name can't be changed: images are pushed and pulled by it."""

    class Meta:
        model = Repository
        fields = ('description', 'visibility')
        widgets = {
            'visibility': forms.RadioSelect,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.is_official:
            del self.fields['visibility']  # always public


class DeleteRepositoryForm(forms.Form):
    full_name = forms.CharField(label='Repository name')

    def __init__(self, *args, repository, **kwargs):
        super().__init__(*args, **kwargs)
        self.repository = repository
        self.fields['full_name'].help_text = f'Type {repository.full_name()} to confirm.'

    def clean_full_name(self):
        full_name = self.cleaned_data['full_name'].strip()
        if full_name != self.repository.full_name():
            raise forms.ValidationError("The name doesn't match.")
        return full_name
