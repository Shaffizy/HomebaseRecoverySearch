"""Exact account balance sign classification; no customer-wide debt inference."""
import re
from decimal import Decimal, InvalidOperation


def balance_tone(value):
    value = '' if value is None else str(value).strip()
    if not re.fullmatch(r'[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?',value):
        return 'unknown'
    try:
        amount=Decimal(value.replace(',',''))
        return 'negative' if amount < 0 else 'nonnegative'
    except InvalidOperation:
        return 'unknown'

