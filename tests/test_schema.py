import pytest
from django.core.management import call_command
from django.urls import reverse


def test_openapi_schema_is_valid_and_warning_free(tmp_path):
    call_command(
        "spectacular", "--validate", "--fail-on-warn", "--file", str(tmp_path / "schema.yml")
    )


@pytest.mark.django_db
def test_swagger_docs_are_served(api_client):
    response = api_client.get(reverse("docs"))

    assert response.status_code == 200
