from django.urls import path

from .demo_views import (
    DeliveryHistoryView,
    DeliveryWarningView,
    FailedWebhookView,
    ResendWebhookView,
    WebhookLogView,
    WebhookReceiverView,
)
from .views import (
    DeliveryCancelView,
    DeliveryRestoreView,
    PartSuppliersView,
    ReceivingEventCreateView,
    SupplierCertificationsView,
)

urlpatterns = [
    path("receiving-events/", ReceivingEventCreateView.as_view(), name="receiving-event-create"),
    path("receiving-events/<int:pk>/cancel/", DeliveryCancelView.as_view(), name="receiving-event-cancel"),
    path("receiving-events/<int:pk>/restore/", DeliveryRestoreView.as_view(), name="receiving-event-restore"),
    path("parts/<str:sku>/suppliers/", PartSuppliersView.as_view(), name="part-suppliers"),
    path("suppliers/<int:pk>/certifications/", SupplierCertificationsView.as_view(), name="supplier-certifications"),
    # Phase 6 demo-only endpoints -- not part of the real API surface.
    path("demo/webhook-receiver/<int:supplier_id>/", WebhookReceiverView.as_view(), name="demo-webhook-receiver"),
    path("demo/order-lines/<int:pk>/deliveries/", DeliveryHistoryView.as_view(), name="demo-delivery-history"),
    path("demo/delivery-warning/", DeliveryWarningView.as_view(), name="demo-delivery-warning"),
    path("demo/webhook-log/", WebhookLogView.as_view(), name="demo-webhook-log"),
    path("demo/failed-webhooks/", FailedWebhookView.as_view(), name="demo-failed-webhooks"),
    path("demo/failed-webhooks/<int:pk>/resend/", ResendWebhookView.as_view(), name="demo-resend-webhook"),
]
