"""Validate plan prices, dates, signature and wage validation without a database."""
import unittest
from datetime import date
from commercial import PLANS, allowed, feature_for_path, next_period, cents_from_amount, signature_from_json, signature_polylines

class CommercialPolicy(unittest.TestCase):
    def test_prices_and_limits(self):
        for p in PLANS.values():
            self.assertEqual(p["annual"]*5,p["monthly"]*12*4)
        self.assertEqual(PLANS["Lite"]["users"],1)
        self.assertEqual(PLANS["Standard"]["users"],3)
        self.assertEqual((PLANS["Professional"]["farms"],PLANS["Professional"]["users"]),(3,5))
        self.assertFalse(allowed("Lite","reports"))
        self.assertTrue(allowed("Standard","reports"))
        self.assertTrue(allowed("Standard","employees"))
        self.assertFalse(allowed("Standard","wages"))
        self.assertTrue(allowed("Professional","wages"))
        self.assertTrue(allowed("Enterprise","approvals"))
        self.assertEqual(feature_for_path("/employees/3/wages"),"wages")
        self.assertEqual(feature_for_path("/employees/wages/3/sign"),"wages")
        self.assertEqual(feature_for_path("/employees/3/attendance"),"wages")
        self.assertIsNone(feature_for_path("/livestock/monitoring"))
        self.assertEqual(next_period(date(2026,1,31)),date(2026,2,28))
        self.assertEqual(next_period(date(2027,2,28),12),date(2028,2,28))
    def test_amounts_and_signature(self):
        self.assertEqual(cents_from_amount("2000.25"),200025)
        for value in ["0","-1","NaN","Infinity","1.001","999999999999"]:
            with self.assertRaises(ValueError): cents_from_amount(value)
        valid="[[[0.1,0.2],[0.3,0.4],[0.5,0.2]]]"
        self.assertEqual(signature_from_json(valid),valid)
        self.assertEqual(len(signature_polylines(valid)),1)
        for value in ["","[]","[[[0,0],[0,0],[0,0]]]","[[[1.1,0],[0,.5],[0,0]]]","[[[0,0],[0,0],[NaN,0]]]","[[[true,0],[0,0],[0,1]]]","x"*65537]:
            with self.assertRaises(ValueError): signature_from_json(value)
if __name__=="__main__":unittest.main()
