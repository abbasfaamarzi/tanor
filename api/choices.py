"""Centralized business choices for Nanrah.

Keep stable values here so models, serializers and services share one source.
"""
from django.db import models


class UserRole(models.TextChoices):
    CUSTOMER = "customer", "مشتری"
    MERCHANT = "merchant", "فروشنده"
    COURIER = "courier", "پیک"
    ADMIN = "admin", "مدیر سامانه"


class CustomerType(models.TextChoices):
    INDIVIDUAL = "individual", "شخصی"
    ORGANIZATION = "organization", "سازمانی"


class MerchantType(models.TextChoices):
    HOME = "home", "خانگی"
    PRIVATE = "private", "خصوصی"
    GOVERNMENT = "government", "دولتی"
    OTHER = "other", "سایر"


class CourierApproval(models.TextChoices):
    PENDING = "pending", "در انتظار بررسی"
    APPROVED = "approved", "تأیید شده"
    REJECTED = "rejected", "رد شده"
    SUSPENDED = "suspended", "تعلیق شده"


class CourierAvailability(models.TextChoices):
    OFFLINE = "offline", "خارج از دسترس"
    AVAILABLE = "available", "آزاد"
    BUSY = "busy", "مشغول"
    ON_DELIVERY = "on_delivery", "در حال تحویل سفارش"


class ProductSalesMode(models.TextChoices):
    MARKETPLACE = "marketplace", "بازارگاه"
    OWNED = "owned", "فروش اختصاصی نان‌راه"


class BreadType(models.TextChoices):
    SANGAK = "sangak", "سنگک"
    BARBARI = "barbari", "بربری"
    TAFTON = "tafton", "تافتون"
    LAVASH = "lavash", "لواش"
    OTHER = "other", "سایر"


class OrderDeliveryType(models.TextChoices):
    IMMEDIATE = "immediate", "فوری"
    MORNING = "morning", "صبح"
    LUNCH = "lunch", "ظهر"
    DINNER = "dinner", "شام"


class OrderPaymentMethod(models.TextChoices):
    CASH = "cash", "نقدی در محل"
    POS = "pos", "کارت‌خوان پیک"
    TRANSFER = "transfer", "کارت‌به‌کارت"
    ONLINE = "online", "پرداخت آنلاین آزمایشی"


class OrderStatus(models.TextChoices):
    NEW = "new", "در انتظار پذیرش فروشنده"
    ACCEPTED = "accepted", "تأیید فروشنده"
    PREPARING = "preparing", "در حال آماده‌سازی"
    READY = "ready", "آماده تحویل به پیک"
    COURIER_ACCEPTED = "courier_accepted", "پیک پذیرفت"
    PICKED_UP = "picked_up", "تحویل پیک شد"
    DELIVERED = "delivered", "تحویل شد"
    CANCELLED = "cancelled", "لغو شد"


class OrderPaymentStatus(models.TextChoices):
    PENDING = "pending", "در انتظار پرداخت"
    PAID = "paid", "پرداخت‌شده"
    REFUNDED = "refunded", "بازپرداخت‌شده"


class ShiftDay(models.TextChoices):
    SATURDAY = "saturday", "شنبه"
    SUNDAY = "sunday", "یکشنبه"
    MONDAY = "monday", "دوشنبه"
    TUESDAY = "tuesday", "سه‌شنبه"
    WEDNESDAY = "wednesday", "چهارشنبه"
    THURSDAY = "thursday", "پنجشنبه"
    FRIDAY = "friday", "جمعه"


class ShiftSlot(models.TextChoices):
    MORNING = "morning", "صبح"
    LUNCH = "lunch", "ظهر"
    DINNER = "dinner", "شام"


class SubscriptionStatus(models.TextChoices):
    ACTIVE = "active", "فعال"
    PAUSED = "paused", "متوقف"
    CANCELLED = "cancelled", "لغو شده"


class SettlementKind(models.TextChoices):
    MERCHANT = "merchant", "تسویه فروشنده"
    COURIER = "courier", "پرداخت کرایه پیک"


class SettlementStatus(models.TextChoices):
    PENDING = "pending", "در انتظار پرداخت"
    BATCHED = "batched", "قرارگرفته در بسته پرداخت"
    PAID = "paid", "پرداخت‌شده"
    CANCELLED = "cancelled", "لغو شده"


class LedgerDirection(models.TextChoices):
    DEBIT = "debit", "بدهکار"
    CREDIT = "credit", "بستانکار"


class PayoutBatchStatus(models.TextChoices):
    DRAFT = "draft", "پیش‌نویس"
    PREPARED = "prepared", "آماده بررسی"
    APPROVED = "approved", "تأیید شده"
    SUBMITTED = "submitted", "ارسال‌شده به بانک"
    PAID = "paid", "پرداخت‌شده"
    FAILED = "failed", "دارای خطا"
    CANCELLED = "cancelled", "لغو شده"


class PayoutItemStatus(models.TextChoices):
    PENDING = "pending", "در انتظار"
    PREPARED = "prepared", "آماده پرداخت"
    SUBMITTED = "submitted", "ارسال‌شده"
    PAID = "paid", "پرداخت‌شده"
    FAILED = "failed", "ناموفق"
    CANCELLED = "cancelled", "لغو شده"
