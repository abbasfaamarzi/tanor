from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .choices import BreadType, UserRole
from .location_data import PROVINCE_CITIES, PROVINCE_NAMES
from .validators import validate_iranian_iban


class FoundationChoicesAndLocationsTests(SimpleTestCase):
    def test_existing_role_values_remain_stable(self):
        self.assertEqual(UserRole.CUSTOMER, "customer")
        self.assertEqual(UserRole.MERCHANT, "merchant")

    def test_bread_types_are_centralized(self):
        self.assertIn(BreadType.TAFTON, [value for value, _ in BreadType.choices])

    def test_version146_location_dataset_has_31_provinces(self):
        self.assertEqual(len(PROVINCE_NAMES), 31)
        self.assertEqual(set(PROVINCE_NAMES), set(PROVINCE_CITIES))
        self.assertTrue(all(PROVINCE_CITIES[name] for name in PROVINCE_NAMES))

    def test_iranian_iban_checksum_is_bank_agnostic(self):
        body = "123456789012345678901234"
        rearranged = body + "182700"
        remainder = int(rearranged) % 97
        check_digits = f"{(98 - remainder) % 97:02d}"
        valid_iban = f"IR{check_digits}{body}"
        validate_iranian_iban(valid_iban)
        with self.assertRaises(ValidationError):
            validate_iranian_iban(valid_iban[:-1] + ("0" if valid_iban[-1] != "0" else "1"))
