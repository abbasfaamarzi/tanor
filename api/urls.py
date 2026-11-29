from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    DemoLoginView, LogoutView, MeView, BootstrapView, ProductViewSet, BankViewSet,
    PaymentAccountViewSet, AddressViewSet, OrderViewSet, CourierProfileView,
    CourierAdminViewSet, CourierShiftViewSet, SubscriptionViewSet, SettlementViewSet,
    FinanceSummaryView, PricingConfigView, LedgerEntryViewSet, health,
)

router = DefaultRouter()
router.register("products", ProductViewSet, basename="product")
router.register("banks", BankViewSet, basename="bank")
router.register("payment-accounts", PaymentAccountViewSet, basename="payment-account")
router.register("addresses", AddressViewSet, basename="address")
router.register("orders", OrderViewSet, basename="order")
router.register("couriers", CourierAdminViewSet, basename="courier-admin")
router.register("shifts", CourierShiftViewSet, basename="shift")
router.register("subscriptions", SubscriptionViewSet, basename="subscription")
router.register("settlements", SettlementViewSet, basename="settlement")
router.register("ledger", LedgerEntryViewSet, basename="ledger")

urlpatterns = [
    path("health/", health, name="api-health"),
    path("auth/login/", DemoLoginView.as_view(), name="api-login"),
    path("auth/logout/", LogoutView.as_view(), name="api-logout"),
    path("auth/me/", MeView.as_view(), name="api-me"),
    path("bootstrap/", BootstrapView.as_view(), name="api-bootstrap"),
    path("courier-profile/", CourierProfileView.as_view(), name="courier-profile"),
    path("finance/summary/", FinanceSummaryView.as_view(), name="finance-summary"),
    path("pricing/", PricingConfigView.as_view(), name="pricing-config"),
    path("", include(router.urls)),
]
