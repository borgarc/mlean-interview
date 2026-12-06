from rest_framework.routers import DefaultRouter

from work_orders.views import WorkOrderViewSet

router = DefaultRouter(trailing_slash=True)
router.register("work-orders", WorkOrderViewSet, basename="work-order")

urlpatterns = router.urls
