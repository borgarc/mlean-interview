from typing import Any

from celery.result import AsyncResult
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .health import check_database, check_redis
from .serializers import HealthSerializer, TaskEnqueuedSerializer, TaskStatusSerializer
from .tasks import ping


class HealthView(APIView):
    """Liveness/readiness probe: reports whether PostgreSQL and Redis are reachable."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: HealthSerializer, 503: HealthSerializer})
    def get(self, request: Request) -> Response:
        checks = {"database": check_database(), "redis": check_redis()}
        healthy = all(checks.values())
        payload = {
            "status": "ok" if healthy else "error",
            "checks": {name: "ok" if ok else "error" for name, ok in checks.items()},
        }
        http_status = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(payload, status=http_status)


class PingTaskView(APIView):
    """Enqueue the demo `ping` Celery task."""

    @extend_schema(request=None, responses={202: TaskEnqueuedSerializer})
    def post(self, request: Request) -> Response:
        result = ping.delay()
        return Response({"task_id": result.id}, status=status.HTTP_202_ACCEPTED)


class TaskStatusView(APIView):
    """Return the state (and result, once finished) of a Celery task."""

    @extend_schema(responses={200: TaskStatusSerializer})
    def get(self, request: Request, task_id: str) -> Response:
        result: AsyncResult[Any] = AsyncResult(task_id)
        return Response(
            {
                "task_id": task_id,
                "status": result.status,
                "result": result.result if result.successful() else None,
            }
        )
