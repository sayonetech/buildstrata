from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """The user model (AUTH_USER_MODEL), made before the first migration as Django advises for a new project.

    Empty for now: add fields here and run `make migration`. Swapping the model later, once tables exist, is hard.
    https://docs.djangoproject.com/en/6.1/topics/auth/customizing/#using-a-custom-user-model-when-starting-a-project
    """
