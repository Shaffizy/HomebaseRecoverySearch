"""Exact account balance sign classification; no customer-wide debt inference."""
import re
from decimal import Decimal, InvalidOperation


def balance_value(value):
    if isinstance(value,bool) or value is None:
        return None
    if isinstance(value,(Decimal,int,float)):
        text = str(value)
    elif isinstance(value,str):
        text = value.strip()
        if not re.fullmatch(r'[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?',text):
            return None
    else:
        return None
    try:
        amount = Decimal(text.replace(',',''))
        return amount if amount.is_finite() else None
    except InvalidOperation:
        return None


def balance_tone(value):
    amount = balance_value(value)
    return 'unknown' if amount is None else 'negative' if amount < 0 else 'nonnegative'

