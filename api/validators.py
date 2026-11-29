"""Validation helpers for Iranian bank account identifiers."""
import re

from django.core.exceptions import ValidationError


_DIGIT_TRANSLATION = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


def normalize_iranian_digits(value):
    return str(value or "").translate(_DIGIT_TRANSLATION)


def normalize_iranian_iban(value):
    return normalize_iranian_digits(value).replace(" ", "").replace("-", "").upper()


def validate_iranian_iban(value):
    """Validate an Iranian IBAN using its country format and standard MOD-97 checksum.

    No destination-bank allow-list is used: any checksum-valid IR IBAN is accepted.
    """
    iban = normalize_iranian_iban(value)
    if not re.fullmatch(r"IR[0-9]{24}", iban):
        raise ValidationError("شماره شبا باید با IR شروع شود و دقیقاً ۲۴ رقم پس از آن داشته باشد.")
    rearranged = iban[4:] + iban[:4]
    expanded = "".join(str(ord(char) - 55) if char.isalpha() else char for char in rearranged)
    if int(expanded) % 97 != 1:
        raise ValidationError("شماره شبا معتبر نیست؛ رقم‌های کنترلی آن تطبیق ندارند.")


def validate_iranian_card_number(value):
    """Validate a 16-digit Iranian card number with the Luhn checksum."""
    number = normalize_iranian_digits(value).replace(" ", "").replace("-", "")
    if not re.fullmatch(r"[0-9]{16}", number):
        raise ValidationError("شماره کارت باید دقیقاً ۱۶ رقم باشد.")
    total = 0
    for index, char in enumerate(reversed(number)):
        digit = int(char)
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    if total % 10:
        raise ValidationError("شماره کارت معتبر نیست.")
