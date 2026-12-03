import unittest
from decimal import Decimal
from app.services.mtf_rules import bag_rate, handling_amount, transport_amount

class MTFTests(unittest.TestCase):
    def test_weight_boundaries(self):
        self.assertEqual(bag_rate("I.1(b)", 42), 198)
        self.assertEqual(bag_rate("I.1(b)", 52), 282)
        self.assertEqual(bag_rate("I.1(b)", "52.01"), 425)

    def test_handling(self):
        self.assertEqual(handling_amount("I.1(b)", 1000, 50, 100), 2820)
        self.assertEqual(handling_amount("I.1(b)", 1000, 50, 60), 1692)

    def test_transport(self):
        self.assertEqual(transport_amount(5, 1, 100), Decimal("46.90"))
        self.assertEqual(transport_amount(10, 1, 100), Decimal("75.80"))
        self.assertEqual(transport_amount(20, 1, 100), Decimal("106.30"))
        self.assertEqual(transport_amount(40, 1, 100), Decimal("117.70"))

    def test_invalid(self):
        for args in [("unknown", 100, 50, 100), ("I.8", -1, 50, 100), ("I.8", 1.5, 50, 100)]:
            with self.assertRaises(ValueError):
                handling_amount(*args)
        with self.assertRaises(ValueError):
            transport_amount(41, 1, 100)

if __name__ == "__main__":
    unittest.main()
