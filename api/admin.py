from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    User, Bank, PaymentAccount, Merchant, CourierProfile, Address, Product,
    PricingConfig, Order, OrderItem, CourierShift, Subscription, Settlement,
    LedgerEntry, AuditLog, Province, City, District, Neighborhood,
    UserBankAccount, PlatformPayoutAccount, PayoutBatch, PayoutItem,
)


@admin.register(User)
class NanrahUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("اطلاعات نان‌راه", {"fields": ("mobile", "full_name", "role", "customer_type")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("اطلاعات نان‌راه", {"fields": ("mobile", "full_name", "role", "customer_type")}),)
    list_display = ("username", "mobile", "full_name", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "mobile", "full_name")


for model in [
    Bank, PaymentAccount, Merchant, CourierProfile, Address, Product, PricingConfig,
    Order, OrderItem, CourierShift, Subscription, Settlement, LedgerEntry, AuditLog,
    Province, City, District, Neighborhood, UserBankAccount, PlatformPayoutAccount,
    PayoutBatch, PayoutItem,
]:
    admin.site.register(model)
