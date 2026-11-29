"""Load province and city reference data idempotently."""
from django.core.management.base import BaseCommand
from django.db import transaction

from api.location_data import PROVINCE_CITIES, PROVINCE_NAMES
from api.models import City, Province


class Command(BaseCommand):
    help = "Import the province/city reference list from version146.json."

    @transaction.atomic
    def handle(self, *args, **options):
        province_count = 0
        city_count = 0
        for province_name in PROVINCE_NAMES:
            province, _ = Province.objects.get_or_create(name=province_name)
            province_count += 1
            for raw_city_name in PROVINCE_CITIES.get(province_name, []):
                city_name = raw_city_name.strip()
                if not city_name:
                    continue
                City.objects.get_or_create(province=province, name=city_name)
                city_count += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"استان‌های مرجع: {province_count} | شهرهای مرجع: {city_count}"
            )
        )
