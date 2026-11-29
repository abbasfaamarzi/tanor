from decimal import Decimal
import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone

from .choices import (
    BreadType, CourierApproval, CourierAvailability, CustomerType, LedgerDirection,
    MerchantType, OrderDeliveryType, OrderPaymentMethod, OrderPaymentStatus,
    OrderStatus, PayoutBatchStatus, PayoutItemStatus, ProductSalesMode,
    SettlementKind, SettlementStatus, ShiftDay, ShiftSlot, SubscriptionStatus, UserRole,
)
from .validators import (
    normalize_iranian_digits, normalize_iranian_iban,
    validate_iranian_card_number, validate_iranian_iban,
)


class User(AbstractUser):
    Role = UserRole

    mobile = models.CharField(max_length=16, unique=True, db_index=True)
    full_name = models.CharField(max_length=160, blank=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CUSTOMER)
    customer_type = models.CharField(
        max_length=20, choices=CustomerType.choices,
        default=CustomerType.INDIVIDUAL, blank=True,
    )
    REQUIRED_FIELDS = ["mobile"]

    def __str__(self):
        return self.full_name or self.mobile or self.username


class Bank(models.Model):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class PaymentAccount(models.Model):
    bank = models.ForeignKey(Bank, on_delete=models.PROTECT, related_name="payment_accounts")
    title = models.CharField(max_length=100, default="حساب دریافت نان‌راه")
    card_masked = models.CharField(max_length=32)
    owner_name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.bank.name} · {self.card_masked}"


class Merchant(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="merchant")
    name = models.CharField(max_length=160)
    city = models.CharField(max_length=80, default="تهران")
    province = models.ForeignKey("Province", null=True, blank=True, on_delete=models.PROTECT, related_name="merchants")
    city_ref = models.ForeignKey("City", null=True, blank=True, on_delete=models.PROTECT, related_name="merchants")
    merchant_type = models.CharField(max_length=16, choices=MerchantType.choices, default=MerchantType.PRIVATE)
    address = models.CharField(max_length=300, blank=True)
    is_platform_owned = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class CourierProfile(models.Model):
    Approval = CourierApproval
    Availability = CourierAvailability

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="courier_profile")
    city = models.CharField(max_length=80, default="تهران")
    province = models.ForeignKey("Province", null=True, blank=True, on_delete=models.PROTECT, related_name="courier_profiles")
    city_ref = models.ForeignKey("City", null=True, blank=True, on_delete=models.PROTECT, related_name="courier_profiles")
    availability = models.CharField(max_length=16, choices=Availability.choices, default=Availability.OFFLINE)
    approval_status = models.CharField(max_length=16, choices=Approval.choices, default=Approval.PENDING)
    pos_bank = models.ForeignKey(Bank, null=True, blank=True, on_delete=models.PROTECT, related_name="couriers")
    vehicle_type = models.CharField(max_length=40, default="موتورسیکلت")
    application_note = models.TextField(blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} · {self.get_approval_status_display()}"


class Address(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="addresses")
    title = models.CharField(max_length=50)
    city = models.CharField(max_length=80, default="تهران")
    province = models.ForeignKey("Province", null=True, blank=True, on_delete=models.PROTECT, related_name="addresses")
    city_ref = models.ForeignKey("City", null=True, blank=True, on_delete=models.PROTECT, related_name="addresses")
    district = models.ForeignKey("District", null=True, blank=True, on_delete=models.PROTECT, related_name="addresses")
    neighborhood_ref = models.ForeignKey("Neighborhood", null=True, blank=True, on_delete=models.PROTECT, related_name="addresses")
    county = models.CharField(max_length=100, blank=True)
    neighborhood = models.CharField(max_length=120, blank=True)
    main_street = models.CharField(max_length=160, blank=True)
    address_line = models.CharField(max_length=500)
    details = models.CharField(max_length=250, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "-created_at"]

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} — {self.city}"


class Product(models.Model):
    SalesMode = ProductSalesMode

    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=80, default="سنتی")
    bread_type = models.CharField(max_length=24, choices=BreadType.choices, default=BreadType.OTHER)
    description = models.TextField(blank=True)
    image_url = models.URLField(blank=True)
    unit = models.CharField(max_length=30, default="عدد")
    weight_label = models.CharField(max_length=80, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=0, validators=[MinValueValidator(Decimal("0"))])
    cost = models.DecimalField(max_digits=12, decimal_places=0, validators=[MinValueValidator(Decimal("0"))])
    sales_mode = models.CharField(max_length=16, choices=SalesMode.choices, default=SalesMode.MARKETPLACE)
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("8.50"), validators=[MinValueValidator(0), MaxValueValidator(50)])
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return self.name


class PricingConfig(models.Model):
    commission_default = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("8.50"), validators=[MinValueValidator(0), MaxValueValidator(50)])
    service_fee = models.DecimalField(max_digits=12, decimal_places=0, default=Decimal("8000"), validators=[MinValueValidator(Decimal("0"))])
    variable_cost = models.DecimalField(max_digits=12, decimal_places=0, default=Decimal("4000"), validators=[MinValueValidator(Decimal("0"))])
    delivery_fees = models.JSONField(default=dict)
    courier_fares = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def current(cls):
        config, _ = cls.objects.get_or_create(
            pk=1,
            defaults={
                "delivery_fees": {"immediate": 45000, "morning": 35000, "lunch": 35000, "dinner": 39000},
                "courier_fares": {"immediate": 35000, "morning": 27000, "lunch": 27000, "dinner": 30000},
            },
        )
        return config


class Order(models.Model):
    DeliveryType = OrderDeliveryType
    PaymentMethod = OrderPaymentMethod
    Status = OrderStatus
    PaymentStatus = OrderPaymentStatus

    code = models.CharField(max_length=24, unique=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="orders")
    courier = models.ForeignKey(CourierProfile, null=True, blank=True, on_delete=models.PROTECT, related_name="orders")
    address = models.ForeignKey(Address, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    address_snapshot = models.CharField(max_length=700)
    delivery_type = models.CharField(max_length=16, choices=DeliveryType.choices, default=DeliveryType.LUNCH)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    delivery_window = models.CharField(max_length=80, blank=True)
    payment_method = models.CharField(max_length=16, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    payment_status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    payment_reference = models.CharField(max_length=100, blank=True)
    payment_account = models.ForeignKey(PaymentAccount, null=True, blank=True, on_delete=models.PROTECT)
    payment_bank_snapshot = models.CharField(max_length=80, blank=True)
    courier_pos_bank_snapshot = models.CharField(max_length=80, blank=True)
    customer_note = models.TextField(blank=True)

    items_total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    marketplace_total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    owned_total = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    commission_amount = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    merchant_payable = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    owned_cogs = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    marketplace_vendor_cost_info = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    courier_fare = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    service_fee = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    variable_cost = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    grand_total = models.DecimalField(max_digits=14, decimal_places=0, default=0)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    cash_collected = models.BooleanField(default=False)
    cash_remitted = models.BooleanField(default=False)
    finance_posted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"NR-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="order_items")
    name_snapshot = models.CharField(max_length=160)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(max_digits=12, decimal_places=0)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=0)
    sales_mode = models.CharField(max_length=16, choices=Product.SalesMode.choices)
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class CourierShift(models.Model):
    SLOT_CHOICES = ShiftSlot.choices
    DAY_CHOICES = ShiftDay.choices
    courier = models.ForeignKey(CourierProfile, on_delete=models.CASCADE, related_name="shifts")
    days = models.JSONField(default=list)
    slots = models.JSONField(default=list)
    accepts_immediate = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    starts_at = models.TimeField(null=True, blank=True)
    ends_at = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["courier_id", "id"]


class Subscription(models.Model):
    Status = SubscriptionStatus

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="subscriptions")
    address = models.ForeignKey(Address, on_delete=models.PROTECT, related_name="subscriptions")
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    days = models.JSONField(default=list)
    slot = models.CharField(max_length=16, choices=ShiftSlot.choices)
    starts_on = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)


class Settlement(models.Model):
    Kind = SettlementKind
    Status = SettlementStatus

    kind = models.CharField(max_length=16, choices=Kind.choices)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="settlements")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="settlements")
    amount = models.DecimalField(max_digits=14, decimal_places=0, validators=[MinValueValidator(Decimal("0"))])
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=250, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["kind", "order"], name="unique_order_settlement_kind")]


class LedgerEntry(models.Model):
    Direction = LedgerDirection

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="ledger_entries")
    journal = models.CharField(max_length=20, choices=[("sale", "فروش"), ("cost", "هزینه"), ("collection", "دریافت وجه"), ("remittance", "واریز وجه نقد")])
    account = models.CharField(max_length=40)
    direction = models.CharField(max_length=8, choices=Direction.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=0, validators=[MinValueValidator(Decimal("0"))])
    description = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=60)
    object_id = models.CharField(max_length=80)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Province(models.Model):
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "استان"
        verbose_name_plural = "استان‌ها"

    def __str__(self):
        return self.name


class City(models.Model):
    province = models.ForeignKey(Province, on_delete=models.PROTECT, related_name="cities")
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["province", "name"], name="unique_city_per_province")
        ]
        verbose_name = "شهر"
        verbose_name_plural = "شهرها"

    def __str__(self):
        return f"{self.name}، {self.province.name}"


class District(models.Model):
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="districts")
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["city", "name"], name="unique_district_per_city")
        ]
        verbose_name = "شهرستان / منطقه"
        verbose_name_plural = "شهرستان‌ها / مناطق"

    def __str__(self):
        return f"{self.name}، {self.city.name}"


class Neighborhood(models.Model):
    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name="neighborhoods")
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["district", "name"], name="unique_neighborhood_per_district")
        ]
        verbose_name = "محله"
        verbose_name_plural = "محله‌ها"

    def __str__(self):
        return f"{self.name}، {self.district.name}"


class UserBankAccount(models.Model):
    """Destination accounts owned by merchants or couriers; all valid Iranian IBANs are allowed."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bank_accounts"
    )
    bank_name = models.CharField(max_length=100)
    account_holder = models.CharField(max_length=160)
    iban = models.CharField(max_length=26, validators=[validate_iranian_iban])
    card_number = models.CharField(
        max_length=16, blank=True, validators=[validate_iranian_card_number]
    )
    is_primary = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "iban"], name="unique_user_iban"),
            models.UniqueConstraint(
                fields=["user"], condition=models.Q(is_primary=True),
                name="one_primary_bank_account_per_user",
            ),
        ]
        verbose_name = "حساب بانکی کاربر"
        verbose_name_plural = "حساب‌های بانکی کاربران"

    @property
    def masked_card_number(self):
        return f"****-****-****-{self.card_number[-4:]}" if self.card_number else ""

    def save(self, *args, **kwargs):
        self.iban = normalize_iranian_iban(self.iban)
        validate_iranian_iban(self.iban)
        if self.card_number:
            self.card_number = normalize_iranian_digits(self.card_number).replace(" ", "").replace("-", "")
            validate_iranian_card_number(self.card_number)
        if self.is_primary:
            UserBankAccount.objects.filter(user=self.user, is_primary=True).exclude(pk=self.pk).update(is_primary=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.bank_name} · {self.iban[-4:]}"


class PlatformPayoutAccount(models.Model):
    """Separate source account used by the platform for outgoing group payouts."""
    bank_name = models.CharField(max_length=100)
    account_holder = models.CharField(max_length=160)
    iban = models.CharField(max_length=26, validators=[validate_iranian_iban])
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "bank_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"], condition=models.Q(is_default=True),
                name="one_default_platform_payout_account",
            )
        ]
        verbose_name = "حساب مبدأ پرداخت نان‌راه"
        verbose_name_plural = "حساب‌های مبدأ پرداخت نان‌راه"

    def save(self, *args, **kwargs):
        self.iban = normalize_iranian_iban(self.iban)
        validate_iranian_iban(self.iban)
        if self.is_default:
            PlatformPayoutAccount.objects.filter(is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.bank_name} · {self.iban[-4:]}"


class PayoutBatch(models.Model):
    """A daily or scheduled group of outgoing transfers."""
    code = models.CharField(max_length=32, unique=True, blank=True)
    scheduled_date = models.DateField(db_index=True)
    source_account = models.ForeignKey(
        PlatformPayoutAccount, null=True, blank=True, on_delete=models.PROTECT,
        related_name="payout_batches",
    )
    status = models.CharField(
        max_length=16, choices=PayoutBatchStatus.choices, default=PayoutBatchStatus.DRAFT
    )
    total_gross_amount = models.DecimalField(max_digits=18, decimal_places=0, default=0)
    total_fee_amount = models.DecimalField(max_digits=18, decimal_places=0, default=0)
    total_net_amount = models.DecimalField(max_digits=18, decimal_places=0, default=0)
    item_count = models.PositiveIntegerField(default=0)
    output_file = models.FileField(upload_to="payouts/%Y/%m/", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="created_payout_batches",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="approved_payout_batches",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scheduled_date", "-created_at"]
        verbose_name = "بسته پرداخت گروهی"
        verbose_name_plural = "بسته‌های پرداخت گروهی"

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"PAY-{uuid.uuid4().hex[:12].upper()}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class PayoutItem(models.Model):
    """One immutable transfer instruction for one settlement."""
    batch = models.ForeignKey(PayoutBatch, on_delete=models.PROTECT, related_name="items")
    settlement = models.OneToOneField(
        Settlement, on_delete=models.PROTECT, related_name="payout_item"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payout_items"
    )
    destination_bank_name = models.CharField(max_length=100)
    destination_iban_snapshot = models.CharField(max_length=26)
    account_holder_snapshot = models.CharField(max_length=160)
    gross_amount = models.DecimalField(max_digits=16, decimal_places=0)
    fee_amount = models.DecimalField(max_digits=16, decimal_places=0, default=0)
    net_amount = models.DecimalField(max_digits=16, decimal_places=0)
    status = models.CharField(
        max_length=16, choices=PayoutItemStatus.choices, default=PayoutItemStatus.PENDING
    )
    idempotency_key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    tracking_code = models.CharField(max_length=120, blank=True)
    failure_reason = models.CharField(max_length=500, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "ردیف پرداخت گروهی"
        verbose_name_plural = "ردیف‌های پرداخت گروهی"

    def __str__(self):
        return f"{self.batch.code} · {self.settlement_id}"
