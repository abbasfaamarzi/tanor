from decimal import Decimal
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .models import User, Bank, Merchant, CourierProfile, Address, Product, Order, LedgerEntry, Settlement, PaymentAccount
from .services import post_order_finance, post_cash_remittance


class NanrahApiTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(username="09121110001", mobile="09121110001", full_name="مشتری تست", role="customer", password="test")
        self.seller = User.objects.create_user(username="09121110002", mobile="09121110002", full_name="فروشنده تست", role="merchant", password="test")
        self.admin = User.objects.create_user(username="09121110003", mobile="09121110003", full_name="مدیر تست", role="admin", password="test")
        self.courier_user = User.objects.create_user(username="09121110004", mobile="09121110004", full_name="پیک تست", role="courier", password="test")
        self.bank = Bank.objects.create(name="بانک تست")
        self.merchant = Merchant.objects.create(owner=self.seller, name="نانوایی تست")
        self.courier = CourierProfile.objects.create(user=self.courier_user, approval_status="approved", pos_bank=self.bank)
        self.address = Address.objects.create(user=self.customer, title="خانه", city="تهران", address_line="خیابان تست")
        self.product = Product.objects.create(merchant=self.merchant, name="سنگک تست", category="سنتی", price=Decimal("50000"), cost=Decimal("30000"), sales_mode="marketplace", commission_rate=Decimal("10"))
        self.client = APIClient()

    def test_customer_can_create_single_seller_order(self):
        self.client.force_authenticate(self.customer)
        response = self.client.post("/api/orders/", {
            "items": [{"product_id": self.product.pk, "quantity": 2}],
            "address_id": self.address.pk, "delivery_type": "immediate", "payment_method": "cash",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        order = Order.objects.get(code=response.data["code"])
        self.assertEqual(order.marketplace_total, Decimal("100000"))
        self.assertEqual(order.commission_amount, Decimal("10000"))
        self.assertEqual(order.merchant_payable, Decimal("90000"))
        self.assertNotIn("commission_amount", response.data)  # Internal platform margin stays private.

    def test_pos_payment_requires_admin_confirmation_after_courier_receipt(self):
        order = Order.objects.create(
            customer=self.customer, merchant=self.merchant, courier=self.courier,
            address=self.address, address_snapshot="تهران، خیابان تست", delivery_type="lunch",
            payment_method="pos", items_total=Decimal("50000"), marketplace_total=Decimal("50000"),
            commission_amount=Decimal("5000"), merchant_payable=Decimal("45000"),
            delivery_fee=Decimal("35000"), courier_fare=Decimal("27000"), service_fee=Decimal("8000"),
            variable_cost=Decimal("4000"), grand_total=Decimal("93000"), status="picked_up",
        )
        self.client.force_authenticate(self.courier_user)
        delivered = self.client.post(f"/api/orders/{order.pk}/deliver/", {"payment_reference": "123456"}, format="json")
        self.assertEqual(delivered.status_code, 200, delivered.data)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PENDING)
        self.assertEqual(order.payment_reference, "123456")
        self.assertFalse(LedgerEntry.objects.filter(order=order, journal="collection").exists())

        self.client.force_authenticate(self.admin)
        confirmed = self.client.post(f"/api/orders/{order.pk}/confirm-payment/", {}, format="json")
        self.assertEqual(confirmed.status_code, 200, confirmed.data)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(LedgerEntry.objects.filter(order=order, journal="collection").count(), 2)

    def test_customer_cannot_view_admin_finance(self):
        self.client.force_authenticate(self.customer)
        response = self.client.get("/api/finance/summary/")
        self.assertEqual(response.status_code, 403)

    def test_finance_journals_balance_and_are_idempotent(self):
        order = Order.objects.create(
            customer=self.customer, merchant=self.merchant, courier=self.courier,
            address=self.address, address_snapshot="تهران، خیابان تست", delivery_type="lunch",
            payment_method="cash", items_total=Decimal("100000"), marketplace_total=Decimal("100000"),
            commission_amount=Decimal("10000"), merchant_payable=Decimal("90000"),
            delivery_fee=Decimal("35000"), courier_fare=Decimal("27000"), service_fee=Decimal("8000"),
            variable_cost=Decimal("4000"), grand_total=Decimal("143000"), status="delivered", cash_collected=True, payment_status="paid",
        )
        post_order_finance(order)
        first_count = LedgerEntry.objects.filter(order=order).count()
        post_order_finance(order)
        self.assertEqual(LedgerEntry.objects.filter(order=order).count(), first_count)
        for journal in ["sale", "cost", "collection"]:
            entries = LedgerEntry.objects.filter(order=order, journal=journal)
            debit = sum((e.amount for e in entries if e.direction == "debit"), Decimal("0"))
            credit = sum((e.amount for e in entries if e.direction == "credit"), Decimal("0"))
            self.assertEqual(debit, credit)
        self.assertEqual(Settlement.objects.filter(order=order).count(), 2)
        order.cash_remitted = True
        order.save(update_fields=["cash_remitted"])
        post_cash_remittance(order)
        remit = LedgerEntry.objects.filter(order=order, journal="remittance")
        self.assertEqual(remit.count(), 2)
        self.assertEqual(sum((e.amount for e in remit if e.direction == "debit"), Decimal("0")), sum((e.amount for e in remit if e.direction == "credit"), Decimal("0")))


@override_settings(DEBUG=True, DEMO_OTP="1234")
class DemoAuthTests(TestCase):
    def test_demo_login_returns_token_for_seeded_user(self):
        user = User.objects.create_user(username="09121230001", mobile="09121230001", full_name="دمو", role="customer", password="test")
        client = APIClient()
        response = client.post("/api/auth/login/", {"mobile": user.mobile, "role": "customer", "otp": "1234"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("token", response.data)
