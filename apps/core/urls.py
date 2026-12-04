from django.urls import path

from .views import HealthView, PingTaskView, TaskStatusView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("tasks/ping/", PingTaskView.as_view(), name="task-ping"),
    path("tasks/<str:task_id>/", TaskStatusView.as_view(), name="task-status"),
]
