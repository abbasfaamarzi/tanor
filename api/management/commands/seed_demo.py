from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from api.models import User, Bank, PaymentAccount, Merchant, CourierProfile, Address, Product, PricingConfig, CourierShift


class Command(BaseCommand):
    help = "ایجاد داده‌های نمایشی نان‌راه (کاربران، بانک‌ها، نانوایی‌ها و محصولات)"

    @transaction.atomic
    def handle(self, *args, **options):
        bank_data = ["بانک ملت", "بانک ملی", "بانک سامان", "بانک تجارت", "بانک پاسارگاد"]
        banks = {name: Bank.objects.get_or_create(name=name)[0] for name in bank_data}

        users = [
            ("09121234567", "مریم رضایی", User.Role.CUSTOMER),
            ("09120000002", "نانوایی بهار", User.Role.MERCHANT),
            ("09120000003", "علی کریمی", User.Role.COURIER),
            ("09120000004", "مدیر نان‌راه", User.Role.ADMIN),
            ("09120000006", "مهسا احمدی", User.Role.COURIER),
        ]
        saved = {}
        for mobile, name, role in users:
            user, created = User.objects.get_or_create(mobile=mobile, defaults={
                "username": mobile, "full_name": name, "role": role, "is_active": True,
            })
            if created:
                user.set_unusable_password()
                user.save(update_fields=["password"])
            saved[mobile] = user

        merchant, _ = Merchant.objects.get_or_create(owner=saved["09120000002"], defaults={
            "name": "نانوایی بهار", "city": "تهران", "address": "تهران، خیابان ولیعصر", "is_platform_owned": False,
        })
        owned_user, _ = User.objects.get_or_create(mobile="09120000007", defaults={
            "username": "09120000007", "full_name": "فروشگاه نان‌راه", "role": User.Role.MERCHANT,
        })
        if not owned_user.has_usable_password():
            owned_user.set_unusable_password(); owned_user.save()
        owned_merchant, _ = Merchant.objects.get_or_create(owner=owned_user, defaults={
            "name": "فروشگاه نان‌راه", "city": "تهران", "address": "مرکز توزیع نان‌راه", "is_platform_owned": True,
        })

        PaymentAccount.objects.get_or_create(bank=banks["بانک ملت"], card_masked="6104-33**-****-7821", defaults={
            "title": "حساب دریافت نان‌راه", "owner_name": "شرکت نان‌راه",
        })
        PaymentAccount.objects.get_or_create(bank=banks["بانک سامان"], card_masked="6219-86**-****-9034", defaults={
            "title": "حساب دوم نان‌راه", "owner_name": "شرکت نان‌راه",
        })

        courier, _ = CourierProfile.objects.get_or_create(user=saved["09120000003"], defaults={
            "city": "تهران", "approval_status": CourierProfile.Approval.APPROVED,
            "pos_bank": banks["بانک ملت"], "vehicle_type": "موتورسیکلت",
        })
        pending, _ = CourierProfile.objects.get_or_create(user=saved["09120000006"], defaults={
            "city": "تهران", "approval_status": CourierProfile.Approval.PENDING,
            "pos_bank": banks["بانک سامان"], "vehicle_type": "موتورسیکلت",
        })
        CourierShift.objects.get_or_create(courier=courier, defaults={
            "days": ["saturday", "sunday", "monday", "tuesday", "wednesday", "thursday", "friday"],
            "slots": ["morning", "lunch", "dinner"], "accepts_immediate": True, "is_active": True,
        })

        Address.objects.get_or_create(user=saved["09121234567"], title="خانه", defaults={
            "city": "تهران", "address_line": "خیابان ولیعصر، بالاتر از پارک ساعی، کوچه سرو، پلاک ۲۴",
            "details": "طبقه سوم، واحد ۶", "is_default": True,
        })
        Address.objects.get_or_create(user=saved["09121234567"], title="محل کار", defaults={
            "city": "تهران", "address_line": "خیابان مطهری، خیابان مفتح، پلاک ۱۱۸",
            "details": "تحویل به پذیرش", "is_default": False,
        })

        products = [
            (merchant, "نان سنگک سنتی", "سنتی", 42000, 25500, "marketplace", 8.5, "https://images.unsplash.com/photo-1585478259715-876acc5be8eb?auto=format&fit=crop&w=900&q=82", "عدد", "حدود ۵۰۰ گرم"),
            (merchant, "نان بربری کنجدی", "سنتی", 35000, 20500, "marketplace", 8.5, "https://images.unsplash.com/photo-1608198093002-ad4e005484df?auto=format&fit=crop&w=900&q=82", "عدد", "حدود ۴۲۰ گرم"),
            (merchant, "نان تافتون", "سنتی", 19000, 10500, "marketplace", 8.5, "https://images.unsplash.com/photo-1549931319-a545dcf3bc73?auto=format&fit=crop&w=900&q=82", "عدد", "حدود ۲۲۰ گرم"),
            (owned_merchant, "نان تست سبوس‌دار", "فانتزی", 89000, 47000, "owned", 0, "https://images.unsplash.com/photo-1598373182133-52452f7691ef?auto=format&fit=crop&w=900&q=82", "بسته", "۶۰۰ گرم"),
            (owned_merchant, "نان جو و تخمه", "تخصصی", 76000, 39500, "owned", 0, "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=900&q=82", "بسته", "۴۵۰ گرم"),
            (merchant, "کراسان کره‌ای", "فانتزی", 65000, 37000, "marketplace", 10, "https://images.unsplash.com/photo-1555507036-ab1f4038808a?auto=format&fit=crop&w=900&q=82", "عدد", "حدود ۹۰ گرم"),
        ]
        for m, name, category, price, cost, mode, commission, image, unit, weight in products:
            Product.objects.get_or_create(merchant=m, name=name, defaults={
                "category": category, "price": Decimal(price), "cost": Decimal(cost),
                "sales_mode": mode, "commission_rate": Decimal(str(commission)),
                "image_url": image, "unit": unit, "weight_label": weight,
                "description": "پخت تازه با مشخصات و قیمت نمونه برای آزمایش فرایند سفارش.",
                "is_available": True,
            })

        PricingConfig.current()
        self.stdout.write(self.style.SUCCESS("داده‌های نمونه نان‌راه بررسی و موارد مفقود ایجاد شدند."))
        self.stdout.write("کد ورود نمایشی: 1234")
        self.stdout.write("مشتری: 09121234567 | فروشنده: 09120000002 | پیک تأییدشده: 09120000003 | مدیریت: 09120000004 | پیک در انتظار: 09120000006")
