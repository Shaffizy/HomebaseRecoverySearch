from decimal import Decimal
import unittest
from .balances import balance_tone,balance_value


class BalanceTests(unittest.TestCase):
    def test_valid_json_numbers_keep_sign_even_with_scientific_decimal_representation(self):
        self.assertEqual(balance_tone(Decimal('-1E-7')),'negative')
        self.assertEqual(balance_tone(Decimal('0E-8')),'nonnegative')
        self.assertEqual(balance_tone(Decimal('1E+20')),'nonnegative')
        self.assertEqual(balance_value(Decimal('-1E-7')),Decimal('-0.0000001'))

    def test_missing_invalid_and_nonfinite_values_are_never_assumed_credit(self):
        for value in (None,True,False,'N/A','1,2','NGN 100',float('nan'),Decimal('Infinity')):
            self.assertIsNone(balance_value(value))
            self.assertEqual(balance_tone(value),'unknown')
        self.assertEqual(balance_value('  -1,234.50 '),Decimal('-1234.50'))
