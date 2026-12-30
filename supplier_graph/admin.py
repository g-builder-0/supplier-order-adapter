from django.contrib import admin

from .models import (
    OrderLine,
    Part,
    PurchaseOrder,
    ReceivingEvent,
    SignInAttempts,
    Supplier,
    SupplierPart,
)
from .sign_in import AdminSignInForm

# /admin/ words a locked user name the same way the desk does (D-087).
admin.site.login_form = AdminSignInForm


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_email", "webhook_url", "created_at")
    search_fields = ("name",)


@admin.register(Part)
class PartAdmin(admin.ModelAdmin):
    list_display = ("sku", "name")
    search_fields = ("sku", "name")


@admin.register(SupplierPart)
class SupplierPartAdmin(admin.ModelAdmin):
    list_display = ("supplier", "part", "lead_time_days", "certification_level", "unit_price")
    list_filter = ("certification_level",)
    search_fields = ("supplier__name", "part__sku", "part__name")


class OrderLineInline(admin.TabularInline):
    model = OrderLine
    extra = 1


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("po_number", "supplier", "status", "expected_date", "created_at")
    list_filter = ("status",)
    search_fields = ("po_number", "supplier__name")
    inlines = [OrderLineInline]


@admin.register(OrderLine)
class OrderLineAdmin(admin.ModelAdmin):
    list_display = ("purchase_order", "supplier_part", "quantity_ordered", "quantity_received", "status")
    list_filter = ("status",)


@admin.register(ReceivingEvent)
class ReceivingEventAdmin(admin.ModelAdmin):
    list_display = ("order_line", "quantity", "condition", "received_by", "received_at")
    list_filter = ("condition",)
    readonly_fields = [f.name for f in ReceivingEvent._meta.fields]

    def has_change_permission(self, request, obj=None):
        # Append-only: admin can view but never edit a receiving event.
        return False

    def has_delete_permission(self, request, obj=None):
        # Deleting here would leave the line's figures wrong; the desk cancels instead (D-075).
        return False


@admin.register(SignInAttempts)
class SignInAttemptsAdmin(admin.ModelAdmin):
    """Deleting a record unlocks that user name (D-088)."""

    list_display = ("username", "failures", "locked_until")
    search_fields = ("username",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
