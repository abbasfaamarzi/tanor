from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets, status, permissions
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    User, Bank, PaymentAccount, Merchant, CourierProfile, Address, Product, Order,
    CourierShift, Subscription, Settlement, PricingConfig, AuditLog, LedgerEntry,
)
from .serializers import (
    UserSerializer, BankSerializer, PaymentAccountSerializer, AddressSerializer,
    MerchantSerializer, ProductSerializer, OrderReadSerializer, OrderCreateSerializer,
    CourierProfileSerializer, CourierShiftSerializer, SubscriptionSerializer,
    SettlementSerializer, PricingConfigSerializer, LedgerEntrySerializer,
)
from .permissions import IsAdminRole
from .services import audit, finance_summary, serialize_summary, post_order_finance, post_payment_collection, post_cash_remittance


def digits(value):
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return str(value or "").translate(table).strip()


class DemoLoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        mobile = digits(request.data.get("mobile"))
        otp = digits(request.data.get("otp"))
        role = request.data.get("role")
        if not mobile or not role:
            return Response({"detail": "شماره موبایل و نقش الزامی است."}, status=400)
        if not settings.DEBUG or otp != str(settings.DEMO_OTP):
            return Response({"detail": "کد تأیید معتبر نیست. در محیط توسعه از کد نمایشی استفاده کنید."}, status=400)
        try:
            user = User.objects.get(mobile=mobile, role=role, is_active=True)
        except User.DoesNotExist:
            return Response({"detail": "کاربر نمایشی با این شماره و نقش پیدا نشد. ابتدا دستور seed_demo را اجرا کنید."}, status=404)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": UserSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"detail": "خروج انجام شد."})


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class BootstrapView(APIView):
    def get(self, request):
        user = request.user
        data = {
            "user": UserSerializer(user).data,
            "banks": BankSerializer(Bank.objects.filter(is_active=True), many=True).data,
            "payment_accounts": PaymentAccountSerializer(PaymentAccount.objects.filter(is_active=True).select_related("bank"), many=True).data,
            "products": ProductSerializer(Product.objects.filter(is_available=True, merchant__is_active=True).select_related("merchant"), many=True, context={"request": request}).data if user.role == User.Role.CUSTOMER else [],
        }
        if user.role == User.Role.CUSTOMER:
            data["addresses"] = AddressSerializer(Address.objects.filter(user=user), many=True).data
        if user.role == User.Role.COURIER:
            profile = CourierProfile.objects.filter(user=user).first()
            data["courier_profile"] = CourierProfileSerializer(profile).data if profile else None
        if user.role == User.Role.MERCHANT:
            merchant = Merchant.objects.filter(owner=user).first()
            data["merchant"] = MerchantSerializer(merchant).data if merchant else None
        return Response(data)


class ProductViewSet(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]
    queryset = Product.objects.filter(is_available=True).select_related("merchant")

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.MERCHANT:
            qs = Product.objects.filter(merchant__owner=user).select_related("merchant")
        elif user.role == User.Role.ADMIN:
            qs = Product.objects.all().select_related("merchant")
        else:
            qs = Product.objects.filter(is_available=True, merchant__is_active=True).select_related("merchant")
        category = self.request.query_params.get("category")
        search = self.request.query_params.get("search")
        merchant = self.request.query_params.get("merchant")
        if category:
            qs = qs.filter(category=category)
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(description__icontains=search) | Q(merchant__name__icontains=search))
        if merchant and self.request.user.role == User.Role.ADMIN:
            qs = qs.filter(merchant_id=merchant)
        return qs

    def perform_create(self, serializer):
        if self.request.user.role == User.Role.ADMIN:
            product = serializer.save()
        else:
            if self.request.user.role != User.Role.MERCHANT:
                raise PermissionDenied("فقط مدیریت یا فروشنده می‌تواند محصول ثبت کند.")
            merchant = Merchant.objects.filter(owner=self.request.user, is_active=True).first()
            if not merchant:
                raise PermissionDenied("برای این حساب فروشنده فعالی ثبت نشده است.")
            product = serializer.save(merchant=merchant)
        audit(self.request.user, "product.created", product, {"name": product.name, "price": str(product.price)})

    def perform_update(self, serializer):
        product = self.get_object()
        if self.request.user.role == User.Role.MERCHANT and product.merchant.owner_id != self.request.user.id:
            raise PermissionDenied("اجازه ویرایش محصول فروشنده دیگر را ندارید.")
        if self.request.user.role not in [User.Role.MERCHANT, User.Role.ADMIN]:
            raise PermissionDenied("اجازه ویرایش محصول را ندارید.")
        if (self.request.user.role == User.Role.MERCHANT and product.sales_mode == Product.SalesMode.OWNED
                and "cost" in self.request.data):
            raise PermissionDenied("بهای تمام‌شده محصولات اختصاصی نان‌راه فقط توسط مدیریت قابل ویرایش است.")
        product = serializer.save()
        audit(self.request.user, "product.updated", product, {
            "price": str(product.price), "cost": str(product.cost),
            "sales_mode": product.sales_mode, "is_available": product.is_available,
        })


class BankViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Bank.objects.filter(is_active=True)
    serializer_class = BankSerializer
    permission_classes = [permissions.IsAuthenticated]


class PaymentAccountViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PaymentAccount.objects.filter(is_active=True).select_related("bank")
    serializer_class = PaymentAccountSerializer
    permission_classes = [permissions.IsAuthenticated]


class AddressViewSet(viewsets.ModelViewSet):
    serializer_class = AddressSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if self.request.user.role != User.Role.CUSTOMER:
            raise PermissionDenied("دسترسی نشانی فقط برای مشتری مجاز است.")
        return Address.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        if serializer.validated_data.get("is_default"):
            Address.objects.filter(user=self.request.user).update(is_default=False)
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        if serializer.validated_data.get("is_default"):
            Address.objects.filter(user=self.request.user).update(is_default=False)
        serializer.save()


class OrderViewSet(viewsets.ModelViewSet):
    http_method_names = ["get", "post", "head", "options"]
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Order.objects.select_related("customer", "merchant", "courier__user", "payment_account__bank").prefetch_related("items")
        if user.role == User.Role.ADMIN:
            return qs
        if user.role == User.Role.CUSTOMER:
            return qs.filter(customer=user)
        if user.role == User.Role.MERCHANT:
            return qs.filter(merchant__owner=user)
        if user.role == User.Role.COURIER:
            return qs.filter(courier__user=user)
        return qs.none()

    def get_serializer_class(self):
        return OrderCreateSerializer if self.action == "create" else OrderReadSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        audit(request.user, "order.created", order, {"code": order.code})
        return Response(OrderReadSerializer(order, context={"request": request}).data, status=status.HTTP_201_CREATED)

    def _get_order(self, pk):
        return self.get_object()

    def _status(self, order, new_status, action_name):
        old = order.status
        order.status = new_status
        order.save(update_fields=["status", "updated_at"])
        audit(self.request.user, action_name, order, {"from": old, "to": new_status})
        return Response(OrderReadSerializer(order, context={"request": self.request}).data)

    @action(detail=True, methods=["post"], url_path="accept")
    def accept(self, request, pk=None):
        if request.user.role != User.Role.MERCHANT:
            raise PermissionDenied("فقط فروشنده می‌تواند سفارش را تأیید کند.")
        order = self._get_order(pk)
        if order.status != Order.Status.NEW:
            raise ValidationError("این سفارش در وضعیت قابل پذیرش نیست.")
        return self._status(order, Order.Status.ACCEPTED, "order.accepted")

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        if request.user.role != User.Role.MERCHANT:
            raise PermissionDenied("فقط فروشنده می‌تواند سفارش را رد کند.")
        order = self._get_order(pk)
        if order.status not in [Order.Status.NEW, Order.Status.ACCEPTED]:
            raise ValidationError("این سفارش در این مرحله قابل رد نیست.")
        return self._status(order, Order.Status.CANCELLED, "order.rejected")

    @action(detail=True, methods=["post"], url_path="prepare")
    def prepare(self, request, pk=None):
        if request.user.role != User.Role.MERCHANT:
            raise PermissionDenied("فقط فروشنده مجاز است.")
        order = self._get_order(pk)
        if order.status != Order.Status.ACCEPTED:
            raise ValidationError("ابتدا سفارش باید تأیید شود.")
        return self._status(order, Order.Status.PREPARING, "order.preparing")

    @action(detail=True, methods=["post"], url_path="ready")
    def ready(self, request, pk=None):
        if request.user.role != User.Role.MERCHANT:
            raise PermissionDenied("فقط فروشنده مجاز است.")
        order = self._get_order(pk)
        if order.status not in [Order.Status.ACCEPTED, Order.Status.PREPARING]:
            raise ValidationError("سفارش در وضعیت آماده‌سازی نیست.")
        return self._status(order, Order.Status.READY, "order.ready")

    @action(detail=True, methods=["post"], url_path="assign-courier")
    def assign_courier(self, request, pk=None):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied("فقط مدیریت می‌تواند پیک تخصیص دهد.")
        order = self._get_order(pk)
        try:
            courier = CourierProfile.objects.select_related("user", "pos_bank").get(pk=request.data.get("courier_id"), approval_status=CourierProfile.Approval.APPROVED)
        except CourierProfile.DoesNotExist:
            raise ValidationError({"courier_id": "پیک تأییدشده‌ای با این شناسه پیدا نشد."})
        if order.status != Order.Status.READY:
            raise ValidationError("فقط سفارش آماده تحویل به پیک قابل تخصیص است.")
        if order.address_id and order.address.city.strip() != courier.city.strip():
            raise ValidationError("شهر پیک با شهر نشانی سفارش مطابقت ندارد.")
        active_shifts = courier.shifts.filter(is_active=True)
        reference_dt = order.scheduled_for if order.scheduled_for else timezone.now()
        reference_local = timezone.localtime(reference_dt)
        weekday_keys = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        weekday = weekday_keys[reference_local.weekday()]
        shift_matches = False
        for shift in active_shifts:
            if weekday not in (shift.days or []):
                continue
            accepts_slot = (
                shift.accepts_immediate if order.delivery_type == Order.DeliveryType.IMMEDIATE
                else order.delivery_type in (shift.slots or [])
            )
            if not accepts_slot:
                continue
            if shift.starts_at and reference_local.time() < shift.starts_at:
                continue
            if shift.ends_at and reference_local.time() > shift.ends_at:
                continue
            shift_matches = True
            break
        if not shift_matches:
            raise ValidationError("این پیک در روز و بازه زمانی سفارش، شیفت فعال و قابل تخصیص ندارد.")
        order.courier = courier
        order.courier_pos_bank_snapshot = courier.pos_bank.name if courier.pos_bank else "ثبت نشده"
        order.save(update_fields=["courier", "courier_pos_bank_snapshot", "updated_at"])
        audit(request.user, "order.courier_assigned", order, {"courier_id": courier.pk})
        return Response(OrderReadSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="unassign-courier")
    def unassign_courier(self, request, pk=None):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied("فقط مدیریت مجاز است.")
        order = self._get_order(pk)
        if order.status in [Order.Status.PICKED_UP, Order.Status.DELIVERED]:
            raise ValidationError("پس از دریافت سفارش توسط پیک، لغو تخصیص مجاز نیست.")
        order.courier = None
        order.courier_pos_bank_snapshot = ""
        order.save(update_fields=["courier", "courier_pos_bank_snapshot", "updated_at"])
        audit(request.user, "order.courier_unassigned", order)
        return Response(OrderReadSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="accept-job")
    def accept_job(self, request, pk=None):
        if request.user.role != User.Role.COURIER:
            raise PermissionDenied("فقط پیک مجاز است.")
        order = self._get_order(pk)
        if not order.courier or order.courier.user_id != request.user or order.status != Order.Status.READY:
            raise ValidationError("این مأموریت به شما تخصیص نیافته یا آماده پذیرش نیست.")
        return self._status(order, Order.Status.COURIER_ACCEPTED, "courier.job_accepted")

    @action(detail=True, methods=["post"], url_path="pickup")
    def pickup(self, request, pk=None):
        if request.user.role != User.Role.COURIER:
            raise PermissionDenied("فقط پیک مجاز است.")
        order = self._get_order(pk)
        if not order.courier or order.courier.user_id != request.user or order.status != Order.Status.COURIER_ACCEPTED:
            raise ValidationError("ابتدا باید مأموریت را پذیرفته باشید.")
        return self._status(order, Order.Status.PICKED_UP, "courier.order_picked_up")

    @action(detail=True, methods=["post"], url_path="deliver")
    def deliver(self, request, pk=None):
        if request.user.role != User.Role.COURIER:
            raise PermissionDenied("فقط پیک مجاز است.")
        with transaction.atomic():
            order = Order.objects.select_for_update().select_related("courier__user", "merchant").get(pk=pk)
            if not order.courier or order.courier.user_id != request.user or order.status != Order.Status.PICKED_UP:
                raise ValidationError("ابتدا سفارش باید توسط همین پیک دریافت شده باشد.")
            order.status = Order.Status.DELIVERED
            if order.payment_method == Order.PaymentMethod.CASH:
                order.payment_status = Order.PaymentStatus.PAID
                order.cash_collected = True
            elif order.payment_method == Order.PaymentMethod.POS:
                payment_reference = digits(request.data.get("payment_reference", ""))[:100]
                if not payment_reference:
                    raise ValidationError({"payment_reference": "برای پرداخت کارت‌خوان، کد پیگیری رسید را ثبت کنید."})
                order.payment_reference = payment_reference
                # A courier receipt is evidence for reconciliation, not final bank confirmation.
                order.payment_status = Order.PaymentStatus.PENDING
            order.save()
            post_order_finance(order)
            audit(request.user, "courier.order_delivered", order)
        return Response(OrderReadSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="remit-cash")
    def remit_cash(self, request, pk=None):
        if request.user.role not in [User.Role.COURIER, User.Role.ADMIN]:
            raise PermissionDenied("دسترسی مجاز نیست.")
        order = self._get_order(pk)
        if request.user.role == User.Role.COURIER and (not order.courier or order.courier.user_id != request.user):
            raise PermissionDenied("این سفارش متعلق به شما نیست.")
        if order.payment_method != Order.PaymentMethod.CASH or not order.cash_collected:
            raise ValidationError("برای این سفارش وجه نقدی نزد پیک ثبت نشده است.")
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order.pk)
            order.cash_remitted = True
            order.save(update_fields=["cash_remitted", "updated_at"])
            post_cash_remittance(order)
        audit(request.user, "courier.cash_remitted", order)
        return Response(OrderReadSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="confirm-payment")
    def confirm_payment(self, request, pk=None):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied("فقط مدیریت می‌تواند انتقال بانکی را تأیید کند.")
        order = self._get_order(pk)
        if order.payment_method not in [Order.PaymentMethod.TRANSFER, Order.PaymentMethod.POS]:
            raise ValidationError("تأیید دستی فقط برای کارت‌به‌کارت یا کارت‌خوان انجام می‌شود.")
        payment_reference = digits(request.data.get("payment_reference", request.data.get("reference", "")))[:100]
        if payment_reference:
            order.payment_reference = payment_reference
        if order.payment_method == Order.PaymentMethod.POS and not order.payment_reference:
            raise ValidationError("برای تأیید کارت‌خوان، کد پیگیری تراکنش لازم است.")
        order.payment_status = Order.PaymentStatus.PAID
        order.save(update_fields=["payment_status", "payment_reference", "updated_at"])
        post_payment_collection(order)
        audit(request.user, "order.transfer_confirmed", order)
        return Response(OrderReadSerializer(order, context={"request": request}).data)


class CourierProfileView(APIView):
    def get(self, request):
        if request.user.role != User.Role.COURIER:
            raise PermissionDenied("این مسیر مخصوص پیک است.")
        profile = CourierProfile.objects.filter(user=request.user).first()
        return Response(CourierProfileSerializer(profile).data if profile else None)

    def post(self, request):
        if request.user.role != User.Role.COURIER:
            raise PermissionDenied("این مسیر مخصوص پیک است.")
        profile, created = CourierProfile.objects.get_or_create(user=request.user)
        serializer = CourierProfileSerializer(profile, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save(approval_status=CourierProfile.Approval.PENDING if created else profile.approval_status)
        audit(request.user, "courier.application_submitted", profile)
        return Response(CourierProfileSerializer(profile).data, status=status.HTTP_201_CREATED if created else 200)


class CourierAdminViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CourierProfileSerializer
    permission_classes = [IsAdminRole]
    queryset = CourierProfile.objects.select_related("user", "pos_bank").all()

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        profile = self.get_object()
        profile.approval_status = CourierProfile.Approval.APPROVED
        profile.approved_at = timezone.now()
        profile.save(update_fields=["approval_status", "approved_at"])
        audit(request.user, "courier.approved", profile)
        return Response(CourierProfileSerializer(profile).data)

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        profile = self.get_object()
        profile.approval_status = CourierProfile.Approval.REJECTED
        profile.save(update_fields=["approval_status"])
        audit(request.user, "courier.rejected", profile)
        return Response(CourierProfileSerializer(profile).data)


class CourierShiftViewSet(viewsets.ModelViewSet):
    serializer_class = CourierShiftSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if self.request.user.role != User.Role.COURIER:
            raise PermissionDenied("فقط پیک می‌تواند شیفت خود را مدیریت کند.")
        profile = CourierProfile.objects.filter(user=self.request.user).first()
        return CourierShift.objects.filter(courier=profile) if profile else CourierShift.objects.none()

    def perform_create(self, serializer):
        profile = CourierProfile.objects.filter(user=self.request.user).first()
        if not profile:
            raise PermissionDenied("ابتدا پروفایل پیک را تکمیل کنید.")
        if profile.approval_status != CourierProfile.Approval.APPROVED:
            raise PermissionDenied("ثبت شیفت فقط پس از تأیید پیک مجاز است.")
        serializer.save(courier=profile)


class SubscriptionViewSet(viewsets.ModelViewSet):
    serializer_class = SubscriptionSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        if user.role == User.Role.ADMIN:
            return Subscription.objects.select_related("customer", "product", "address")
        if user.role == User.Role.CUSTOMER:
            return Subscription.objects.filter(customer=user).select_related("product", "address")
        raise PermissionDenied("دسترسی به اشتراک‌ها مجاز نیست.")

    def perform_create(self, serializer):
        if self.request.user.role != User.Role.CUSTOMER:
            raise PermissionDenied("فقط مشتری می‌تواند اشتراک بسازد.")
        serializer.save(customer=self.request.user)


class SettlementViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SettlementSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = Settlement.objects.select_related("recipient", "order")

    def get_queryset(self):
        user = self.request.user
        qs = super().get_queryset()
        if user.role == User.Role.ADMIN:
            return qs
        return qs.filter(recipient=user)

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        if request.user.role != User.Role.ADMIN:
            raise PermissionDenied("فقط مدیریت می‌تواند تسویه را پرداخت‌شده ثبت کند.")
        settlement = self.get_object()
        if settlement.status != Settlement.Status.PENDING:
            raise ValidationError("این تسویه در وضعیت انتظار پرداخت نیست.")
        if settlement.order.payment_status != Order.PaymentStatus.PAID:
            raise ValidationError("تا زمان تأیید پرداخت مشتری، تسویه فروشنده یا پیک نباید پرداخت شود.")
        settlement.status = Settlement.Status.PAID
        settlement.paid_at = timezone.now()
        settlement.reference = str(request.data.get("reference", ""))[:100]
        settlement.note = str(request.data.get("note", ""))[:250]
        settlement.save(update_fields=["status", "paid_at", "reference", "note"])
        audit(request.user, "settlement.marked_paid", settlement, {"amount": str(settlement.amount)})
        return Response(SettlementSerializer(settlement).data)


class FinanceSummaryView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(serialize_summary(finance_summary()))


class PricingConfigView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(PricingConfigSerializer(PricingConfig.current()).data)

    def patch(self, request):
        config = PricingConfig.current()
        serializer = PricingConfigSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(request.user, "pricing.updated", config)
        return Response(serializer.data)


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def health(request):
    return Response({"service": "nanrah-api", "status": "ok", "version": "1.0.0"})


class LedgerEntryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LedgerEntrySerializer
    permission_classes = [IsAdminRole]
    queryset = LedgerEntry.objects.select_related("order").all()

    def get_queryset(self):
        qs = super().get_queryset()
        order_code = self.request.query_params.get("order")
        if order_code:
            qs = qs.filter(order__code__icontains=order_code)
        return qs
