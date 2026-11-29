from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from .models import LedgerEntry, Order, Settlement, AuditLog


def audit(actor, action, obj, payload=None):
    AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        object_type=obj.__class__.__name__,
        object_id=str(obj.pk),
        payload=payload or {},
    )


@transaction.atomic
def post_order_finance(order: Order):
    """Post one balanced sale journal and one balanced cost journal exactly once."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.finance_posted_at:
        return

    sale_rows = [
        ("cash_or_receivable", LedgerEntry.Direction.DEBIT, order.grand_total, "وجه قابل وصول از مشتری"),
        ("merchant_payable", LedgerEntry.Direction.CREDIT, order.merchant_payable, "بدهی به فروشنده بازارگاه"),
        ("commission_revenue", LedgerEntry.Direction.CREDIT, order.commission_amount, "درآمد کمیسیون بازارگاه"),
        ("owned_sales_revenue", LedgerEntry.Direction.CREDIT, order.owned_total, "فروش اختصاصی نان‌راه"),
        ("service_revenue", LedgerEntry.Direction.CREDIT, order.service_fee, "درآمد خدمات سفارش"),
        ("delivery_revenue", LedgerEntry.Direction.CREDIT, order.delivery_fee, "کرایه دریافت‌شده از مشتری"),
    ]
    for account, direction, amount, description in sale_rows:
        amount = Decimal(amount or 0)
        if amount:
            LedgerEntry.objects.create(order=order, journal="sale", account=account,
                                       direction=direction, amount=amount, description=description)

    cost_rows = [
        ("owned_cogs", LedgerEntry.Direction.DEBIT, order.owned_cogs, "بهای تمام‌شده نان اختصاصی"),
        ("owned_inventory", LedgerEntry.Direction.CREDIT, order.owned_cogs, "خروج موجودی نان اختصاصی"),
        ("courier_expense", LedgerEntry.Direction.DEBIT, order.courier_fare, "هزینه پرداختنی پیک"),
        ("courier_payable", LedgerEntry.Direction.CREDIT, order.courier_fare, "بدهی کرایه به پیک"),
        ("variable_expense", LedgerEntry.Direction.DEBIT, order.variable_cost, "هزینه متغیر سفارش"),
        ("operating_payable", LedgerEntry.Direction.CREDIT, order.variable_cost, "بدهی هزینه متغیر"),
    ]
    for account, direction, amount, description in cost_rows:
        amount = Decimal(amount or 0)
        if amount:
            LedgerEntry.objects.create(order=order, journal="cost", account=account,
                                       direction=direction, amount=amount, description=description)

    if order.merchant_payable > 0 and not order.merchant.is_platform_owned:
        Settlement.objects.get_or_create(
            kind=Settlement.Kind.MERCHANT, order=order,
            defaults={"recipient": order.merchant.owner, "amount": order.merchant_payable},
        )
    if order.courier_id and order.courier_fare > 0:
        Settlement.objects.get_or_create(
            kind=Settlement.Kind.COURIER, order=order,
            defaults={"recipient": order.courier.user, "amount": order.courier_fare},
        )

    order.finance_posted_at = timezone.now()
    order.save(update_fields=["finance_posted_at", "updated_at"])
    post_payment_collection(order)


@transaction.atomic
def post_payment_collection(order: Order):
    """Move customer receivable to the actual collection channel once paid."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.finance_posted_at or order.payment_status != Order.PaymentStatus.PAID:
        return
    if LedgerEntry.objects.filter(order=order, journal="collection").exists():
        return
    if order.payment_method == Order.PaymentMethod.CASH:
        account, description = "cash_held_by_courier", "وجه نقد دریافت‌شده و نزد پیک"
    elif order.payment_method == Order.PaymentMethod.POS:
        account, description = "courier_pos_clearing", "وصول از کارت‌خوان پیک"
    else:
        account, description = "bank_transfer_clearing", "وصول کارت‌به‌کارت تأییدشده"
    LedgerEntry.objects.create(order=order, journal="collection", account=account,
                               direction=LedgerEntry.Direction.DEBIT, amount=order.grand_total,
                               description=description)
    LedgerEntry.objects.create(order=order, journal="collection", account="customer_receivable",
                               direction=LedgerEntry.Direction.CREDIT, amount=order.grand_total,
                               description="تسویه طلب از مشتری")


@transaction.atomic
def post_cash_remittance(order: Order):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.payment_method != Order.PaymentMethod.CASH or not order.cash_collected or not order.cash_remitted:
        return
    if LedgerEntry.objects.filter(order=order, journal="remittance").exists():
        return
    LedgerEntry.objects.create(order=order, journal="remittance", account="company_cash",
                               direction=LedgerEntry.Direction.DEBIT, amount=order.grand_total,
                               description="وجه نقد تحویل‌شده به شرکت")
    LedgerEntry.objects.create(order=order, journal="remittance", account="cash_held_by_courier",
                               direction=LedgerEntry.Direction.CREDIT, amount=order.grand_total,
                               description="کاهش وجه نزد پیک")


def finance_summary(queryset=None):
    orders = queryset if queryset is not None else Order.objects.filter(status=Order.Status.DELIVERED)
    orders = orders.filter(status=Order.Status.DELIVERED)
    keys = [
        "items_total", "marketplace_total", "owned_total", "commission_amount", "merchant_payable",
        "owned_cogs", "marketplace_vendor_cost_info", "delivery_fee", "courier_fare", "service_fee", "variable_cost",
    ]
    totals = {key: Decimal("0") for key in keys}
    for order in orders:
        for key in keys:
            totals[key] += Decimal(getattr(order, key) or 0)

    totals["platform_revenue"] = totals["owned_total"] + totals["commission_amount"] + totals["service_fee"] + totals["delivery_fee"]
    totals["platform_costs"] = totals["owned_cogs"] + totals["courier_fare"] + totals["variable_cost"]
    totals["contribution_profit"] = totals["platform_revenue"] - totals["platform_costs"]
    totals["logistics_margin"] = totals["delivery_fee"] - totals["courier_fare"]
    totals["gmv"] = totals["items_total"]
    totals["orders_count"] = orders.count()

    active = Order.objects.exclude(status__in=[Order.Status.DELIVERED, Order.Status.CANCELLED])
    totals["in_progress_orders"] = active.count()
    totals["pending_customer_receivables"] = sum(
        (o.grand_total for o in Order.objects.filter(status=Order.Status.DELIVERED, payment_status=Order.PaymentStatus.PENDING)), Decimal("0")
    )
    totals["cash_held_by_couriers"] = sum(
        (o.grand_total for o in Order.objects.filter(status=Order.Status.DELIVERED, payment_method=Order.PaymentMethod.CASH,
                                                      cash_collected=True, cash_remitted=False)), Decimal("0")
    )
    totals["pending_merchant_settlements"] = sum(
        (s.amount for s in Settlement.objects.filter(kind=Settlement.Kind.MERCHANT, status=Settlement.Status.PENDING)), Decimal("0")
    )
    totals["pending_courier_settlements"] = sum(
        (s.amount for s in Settlement.objects.filter(kind=Settlement.Kind.COURIER, status=Settlement.Status.PENDING)), Decimal("0")
    )
    return totals


def serialize_summary(data):
    return {key: int(value) if isinstance(value, Decimal) else value for key, value in data.items()}
