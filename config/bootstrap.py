from django_bootstrap5.renderers import FieldRenderer


class InvalidOnlyFieldRenderer(FieldRenderer):
    """Marks fields with errors red, but doesn't mark the others green."""

    def get_server_side_validation_classes(self):
        return 'is-invalid' if self.field_errors else ''
