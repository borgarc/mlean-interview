from celery import shared_task


@shared_task
def ping() -> str:
    """Trivial task used to verify the API -> broker -> worker -> result backend chain."""
    return "pong"
