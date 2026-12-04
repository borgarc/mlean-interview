from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Project user model. Defined up front so it can be extended without painful migrations."""

    def __str__(self) -> str:
        return self.username
