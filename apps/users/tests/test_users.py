import pytest
from django.contrib.auth import get_user_model

from apps.users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_custom_user_model_is_active():
    assert get_user_model()._meta.label == "users.User"


def test_user_str_is_username():
    user = UserFactory.create(username="borja")

    assert str(user) == "borja"
    assert user.check_password("password")
