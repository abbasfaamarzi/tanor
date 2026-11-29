from decimal import Decimal
from datetime import time
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from .models import (
    User, Bank, PaymentAccount, Merchant, CourierProfile, Address, Product,
    Order, OrderItem, CourierShift, Subscription, Settlement, PricingConfig, LedgerEntry,
)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "mobile", "full_name", "role"]


class BankSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bank
        fields = ["id", "name"]


class PaymentAccountSerializer(serializers.ModelSerializer):
    bank_name = serializers.CharField(source="bank.name", read_only=True)
    class Meta:
        model = PaymentAccount
        fields = ["id", "title", "bank", "bank_name", "card_masked", "owner_name"]


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ["id", "title", "city", "address_line", "details", "is_default", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        request = self.context.get("request")
        if request and request.user.role != User.Role.CUSTOMER:
            raise serializers.ValidationError("فقط مشتری می‌تواند نشانی ثبت کند.")
        return attrs


class MerchantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Merchant
        fields = ["id", "name", "city", "address", "is_platform_owned", "is_active"]


class ProductSerializer(serializers.ModelSerializer):
    merchant_name = serializers.CharField(source="merchant.name", read_only=True)
    class Meta:
        model = Product
        fields = [
            "id", "merchant", "merchant_name", "name", "category", "description",
            "image_url", "unit", "weight_label", "price", "cost", "sales_mode",
            "commission_rate", "is_available",
        ]
        read_only_fields = ["merchant_name"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        role = getattr(getattr(request, "user", None), "role", None)
        if role == User.Role.MERCHANT:
            fields["merchant"].read_only = True
            fields["sales_mode"].read_only = True
            fields["commission_rate"].read_only = True
        elif role != User.Role.ADMIN:
            for field in fields.values():
                field.read_only = True
        return fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        role = getattr(getattr(request, "user", None), "role", None)
        if role not in [User.Role.ADMIN, User.Role.MERCHANT]:
            data.pop("cost", None)
            data.pop("commission_rate", None)
        return data


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.DecimalField(max_digits=14, decimal_places=0, read_only=True)
    class Meta:
        model = OrderItem
        fields = ["id", "product", "name_snapshot", "quantity", "unit_price", "unit_cost", "sales_mode", "commission_rate", "line_total"]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        role = getattr(getattr(request, "user", None), "role", None)
        if role in [User.Role.CUSTOMER, User.Role.COURIER]:
            for field in ["unit_cost", "sales_mode", "commission_rate"]:
                data.pop(field, None)
        return data


class OrderReadSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_mobile = serializers.CharField(source="customer.mobile", read_only=True)
    merchant_name = serializers.CharField(source="merchant.name", read_only=True)
    courier_name = serializers.CharField(source="courier.user.full_name", read_only=True, allow_null=True)
    payment_account_info = PaymentAccountSerializer(source="payment_account", read_only=True)
    payment_method_label = serializers.CharField(source="get_payment_method_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    delivery_label = serializers.CharField(source="get_delivery_type_display", read_only=True)
    class Meta:
        model = Order
        fields = [
            "id", "code", "customer", "customer_name", "customer_mobile", "merchant", "merchant_name",
            "courier", "courier_name", "address", "address_snapshot", "delivery_type", "delivery_label",
            "scheduled_for", "delivery_window", "payment_method", "payment_method_label", "payment_status", "payment_reference",
            "payment_account", "payment_account_info", "payment_bank_snapshot", "courier_pos_bank_snapshot",
            "customer_note", "items", "items_total", "marketplace_total", "owned_total", "commission_amount",
            "merchant_payable", "owned_cogs", "marketplace_vendor_cost_info", "delivery_fee", "courier_fare",
            "service_fee", "variable_cost", "grand_total", "status", "status_label", "cash_collected",
            "cash_remitted", "created_at", "updated_at",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        role = getattr(getattr(request, "user", None), "role", None)
        if role == User.Role.CUSTOMER:
            hidden = ["marketplace_total", "owned_total", "commission_amount", "merchant_payable", "owned_cogs", "marketplace_vendor_cost_info", "courier_fare", "variable_cost"]
            for field in hidden:
                data.pop(field, None)
        elif role == User.Role.COURIER:
            hidden = ["marketplace_total", "owned_total", "commission_amount", "merchant_payable", "owned_cogs", "marketplace_vendor_cost_info", "variable_cost"]
            for field in hidden:
                data.pop(field, None)
        elif role == User.Role.MERCHANT:
            hidden = ["owned_total", "owned_cogs", "marketplace_vendor_cost_info", "courier_fare", "variable_cost", "payment_reference"]
            for field in hidden:
                data.pop(field, None)
        return data


class OrderCreateSerializer(serializers.Serializer):
    items = serializers.ListField(child=serializers.DictField(), allow_empty=False)
    address_id = serializers.IntegerField()
    delivery_type = serializers.ChoiceField(choices=Order.DeliveryType.choices)
    scheduled_for = serializers.DateTimeField(required=False, allow_null=True)
    delivery_window = serializers.CharField(required=False, allow_blank=True, max_length=80)
    payment_method = serializers.ChoiceField(choices=Order.PaymentMethod.choices, default=Order.PaymentMethod.CASH)
    payment_account_id = serializers.IntegerField(required=False, allow_null=True)
    customer_note = serializers.CharField(required=False, allow_blank=True)

    def validate_items(self, items):
        normalized = []
        product_ids = set()
        for index, item in enumerate(items):
            try:
                product_id = int(item.get("product_id", item.get("product")))
                quantity = int(item.get("quantity", item.get("qty", 1)))
            except (TypeError, ValueError):
                raise serializers.ValidationError(f"قلم شماره {index + 1} نامعتبر است.")
            if quantity < 1 or quantity > 100:
                raise serializers.ValidationError("تعداد هر کالا باید بین ۱ تا ۱۰۰ باشد.")
            if product_id in product_ids:
                raise serializers.ValidationError("هر محصول را فقط یک‌بار در فهرست اقلام بفرستید و تعداد را تجمیع کنید.")
            product_ids.add(product_id)
            normalized.append((product_id, quantity))
        products = {p.id: p for p in Product.objects.filter(id__in=product_ids, is_available=True, merchant__is_active=True)}
        if len(products) != len(product_ids):
            raise serializers.ValidationError("یک یا چند محصول در دسترس نیست.")
        merchants = {products[pid].merchant_id for pid, _ in normalized}
        if len(merchants) != 1:
            raise serializers.ValidationError("هر سفارش در نسخه فعلی فقط می‌تواند متعلق به یک فروشنده باشد.")
        self.context["resolved_items"] = [(products[pid], qty) for pid, qty in normalized]
        return items

    def validate(self, attrs):
        request = self.context["request"]
        if request.user.role != User.Role.CUSTOMER:
            raise serializers.ValidationError("ثبت سفارش فقط برای حساب مشتری مجاز است.")
        try:
            address = Address.objects.get(pk=attrs["address_id"], user=request.user)
        except Address.DoesNotExist:
            raise serializers.ValidationError({"address_id": "نشانی انتخاب‌شده متعلق به این حساب نیست."})
        attrs["address"] = address
        merchant = self.context["resolved_items"][0][0].merchant
        if address.city.strip() != merchant.city.strip():
            raise serializers.ValidationError({"address_id": "در نسخه فعلی، نشانی باید در شهر همان فروشنده باشد."})
        delivery_type = attrs["delivery_type"]
        scheduled_for = attrs.get("scheduled_for")
        if delivery_type == Order.DeliveryType.IMMEDIATE:
            if scheduled_for:
                raise serializers.ValidationError({"scheduled_for": "برای سفارش فوری تاریخ زمان‌بندی ارسال نکنید."})
        else:
            if not scheduled_for:
                raise serializers.ValidationError({"scheduled_for": "برای سفارش صبح، ظهر یا شام تاریخ و ساعت تحویل الزامی است."})
            if scheduled_for <= timezone.now():
                raise serializers.ValidationError({"scheduled_for": "زمان تحویل باید در آینده باشد."})
            local_slot_time = timezone.localtime(scheduled_for).time()
            slot_ranges = {
                Order.DeliveryType.MORNING: (time(6, 0), time(10, 0)),
                Order.DeliveryType.LUNCH: (time(11, 0), time(15, 0)),
                Order.DeliveryType.DINNER: (time(17, 0), time(22, 0)),
            }
            start, end = slot_ranges[delivery_type]
            if not (start <= local_slot_time <= end):
                raise serializers.ValidationError({"scheduled_for": "ساعت انتخاب‌شده با بازه صبح، ظهر یا شام هماهنگ نیست."})
        if attrs["payment_method"] == Order.PaymentMethod.TRANSFER:
            account_id = attrs.get("payment_account_id")
            try:
                attrs["payment_account"] = PaymentAccount.objects.select_related("bank").get(pk=account_id, is_active=True)
            except PaymentAccount.DoesNotExist:
                raise serializers.ValidationError({"payment_account_id": "حساب مقصد معتبر را انتخاب کنید."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        request = self.context["request"]
        resolved = self.context["resolved_items"]
        first_product = resolved[0][0]
        merchant = first_product.merchant
        config = PricingConfig.current()
        delivery_type = validated_data["delivery_type"]
        delivery_fee = Decimal(str(config.delivery_fees.get(delivery_type, 35000)))
        courier_fare = Decimal(str(config.courier_fares.get(delivery_type, 27000)))
        items_total = marketplace_total = owned_total = commission = owned_cogs = vendor_cost_info = Decimal("0")
        for product, qty in resolved:
            line = product.price * qty
            cost = product.cost * qty
            items_total += line
            if product.sales_mode == Product.SalesMode.OWNED:
                owned_total += line
                owned_cogs += cost
            else:
                marketplace_total += line
                vendor_cost_info += cost
                rate = product.commission_rate if product.commission_rate > 0 else config.commission_default
                commission += (line * rate / Decimal("100")).quantize(Decimal("1"))
        merchant_payable = marketplace_total - commission
        service_fee = config.service_fee
        variable_cost = config.variable_cost
        transfer_account = validated_data.get("payment_account")
        order = Order.objects.create(
            customer=request.user, merchant=merchant, address=validated_data["address"],
            address_snapshot=f"{validated_data['address'].city}، {validated_data['address'].address_line} {validated_data['address'].details}".strip(),
            delivery_type=delivery_type, scheduled_for=validated_data.get("scheduled_for"),
            delivery_window=validated_data.get("delivery_window", ""),
            payment_method=validated_data["payment_method"], payment_account=transfer_account,
            payment_bank_snapshot=transfer_account.bank.name if transfer_account else "",
            customer_note=validated_data.get("customer_note", ""),
            items_total=items_total, marketplace_total=marketplace_total, owned_total=owned_total,
            commission_amount=commission, merchant_payable=merchant_payable, owned_cogs=owned_cogs,
            marketplace_vendor_cost_info=vendor_cost_info, delivery_fee=delivery_fee, courier_fare=courier_fare,
            service_fee=service_fee, variable_cost=variable_cost,
            grand_total=items_total + delivery_fee + service_fee,
        )
        OrderItem.objects.bulk_create([
            OrderItem(order=order, product=product, name_snapshot=product.name, quantity=qty,
                      unit_price=product.price, unit_cost=product.cost, sales_mode=product.sales_mode,
                      commission_rate=product.commission_rate)
            for product, qty in resolved
        ])
        return order


class CourierProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    mobile = serializers.CharField(source="user.mobile", read_only=True)
    pos_bank_name = serializers.CharField(source="pos_bank.name", read_only=True, allow_null=True)
    class Meta:
        model = CourierProfile
        fields = ["id", "user", "full_name", "mobile", "city", "approval_status", "pos_bank", "pos_bank_name", "vehicle_type", "application_note", "created_at"]
        read_only_fields = ["user", "approval_status"]


class CourierShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = CourierShift
        fields = ["id", "days", "slots", "accepts_immediate", "is_active", "starts_at", "ends_at"]

    def validate(self, attrs):
        valid_days = {"saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"}
        valid_slots = {"morning", "lunch", "dinner"}
        days = attrs.get("days", getattr(self.instance, "days", []))
        slots = attrs.get("slots", getattr(self.instance, "slots", []))
        immediate = attrs.get("accepts_immediate", getattr(self.instance, "accepts_immediate", True))
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if not days or any(day not in valid_days for day in days):
            raise serializers.ValidationError({"days": "حداقل یک روز معتبر انتخاب کنید."})
        if any(slot not in valid_slots for slot in slots):
            raise serializers.ValidationError({"slots": "نوبت انتخاب‌شده معتبر نیست."})
        if not slots and not immediate:
            raise serializers.ValidationError("برای شیفت حداقل یک نوبت یا سفارش فوری را فعال کنید.")
        if starts_at and ends_at and starts_at >= ends_at:
            raise serializers.ValidationError({"ends_at": "پایان شیفت باید بعد از شروع آن باشد."})
        return attrs


class SubscriptionSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    address_label = serializers.CharField(source="address.address_line", read_only=True)
    class Meta:
        model = Subscription
        fields = ["id", "product", "product_name", "address", "address_label", "quantity", "days", "slot", "starts_on", "status", "created_at"]
        read_only_fields = ["id", "customer", "created_at"]

    def validate(self, attrs):
        user = self.context["request"].user
        address = attrs.get("address", getattr(self.instance, "address", None))
        product = attrs.get("product", getattr(self.instance, "product", None))
        if address and address.user_id != user.id:
            raise serializers.ValidationError({"address": "این نشانی متعلق به حساب شما نیست."})
        if product and not product.is_available:
            raise serializers.ValidationError("محصول در دسترس نیست.")
        if "status" in attrs and attrs["status"] not in [Subscription.Status.ACTIVE, Subscription.Status.PAUSED]:
            raise serializers.ValidationError({"status": "وضعیت اشتراک نامعتبر است."})
        days = attrs.get("days", getattr(self.instance, "days", []))
        if not days or any(day not in ["saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"] for day in days):
            raise serializers.ValidationError({"days": "حداقل یک روز معتبر انتخاب کنید."})
        return attrs


class SettlementSerializer(serializers.ModelSerializer):
    recipient_name = serializers.CharField(source="recipient.full_name", read_only=True)
    order_code = serializers.CharField(source="order.code", read_only=True)
    class Meta:
        model = Settlement
        fields = ["id", "kind", "order", "order_code", "recipient", "recipient_name", "amount", "status", "reference", "note", "paid_at", "created_at"]
        read_only_fields = fields


class PricingConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingConfig
        fields = ["commission_default", "service_fee", "variable_cost", "delivery_fees", "courier_fares", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate(self, attrs):
        allowed_slots = {"immediate", "morning", "lunch", "dinner"}
        for field_name in ["delivery_fees", "courier_fares"]:
            values = attrs.get(field_name)
            if values is None:
                continue
            if not isinstance(values, dict) or not set(values).issubset(allowed_slots):
                raise serializers.ValidationError({field_name: "ساختار نرخ‌ها معتبر نیست."})
            normalized = {}
            for slot, raw_value in values.items():
                try:
                    amount = Decimal(str(raw_value))
                except Exception:
                    raise serializers.ValidationError({field_name: f"مبلغ نوبت {slot} معتبر نیست."})
                if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
                    raise serializers.ValidationError({field_name: f"مبلغ نوبت {slot} باید عدد صحیح و غیرمنفی بر حسب تومان باشد."})
                normalized[slot] = int(amount)
            attrs[field_name] = normalized
        return attrs


class LedgerEntrySerializer(serializers.ModelSerializer):
    order_code = serializers.CharField(source="order.code", read_only=True)
    direction_label = serializers.CharField(source="get_direction_display", read_only=True)
    class Meta:
        model = LedgerEntry
        fields = ["id", "order", "order_code", "journal", "account", "direction", "direction_label", "amount", "description", "created_at"]
        read_only_fields = fields
