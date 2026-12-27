from django.core.validators import RegexValidator

# Docker allows only these characters in image names. A username is the namespace of
# the user's repositories (<username>/<name>), so usernames and repository names
# follow the same rule

docker_name_validator = RegexValidator(
    regex=r'^[a-z0-9]+(?:[._-][a-z0-9]+)*$',
    message='Use lower case letters, digits and the separators ._- (not at the start or end).',
)
