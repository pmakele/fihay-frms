"""Smoke/integration tests; always use a disposable local SQLite database."""
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

testdir = tempfile.TemporaryDirectory(prefix="fihay-premium-")
os.environ["DATA_DIR"] = testdir.name
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(testdir.name) / "test.db")
os.environ["SECRET_KEY"] = "temporary-test-key"
os.environ["COOKIE_SECURE"] = "0"
os.environ["ALLOW_REGISTRATION"] = "1"
os.environ.pop("ADMIN_EMAIL", None)
os.environ.pop("ADMIN_PASSWORD", None)

from secure_test_client import SecureTestClient as TestClient
from app import app, SessionLocal, Farm, FarmMembership, User
from farm_analytics import month_start


class PremiumIntegration(unittest.TestCase):
    def test_routes_operations_and_tenant_isolation(self):
        a, b = TestClient(app), TestClient(app)
        self.assertEqual(a.get("/reports", follow_redirects=False).status_code, 303)
        self.assertEqual(a.get("/reports/transactions.csv", follow_redirects=False).status_code, 303)
        for client, name in [(a, "Alpha"), (b, "Beta")]:
            response = client.post("/register", data={"full_name": name, "email": f"{name}@example.invalid", "password": "qa-test-password", "farm_name": name+" Farm", "location": "Test", "total_area_ha": 2}, follow_redirects=False)
            self.assertEqual(response.status_code, 303)
        today = date.today()
        def post(client, url, data):
            response = client.post(url, data=data, follow_redirects=False)
            self.assertEqual(response.status_code, 303, response.text)
        post(a, "/sales", dict(sale_date=today.isoformat(), sale_type="Other", buyer="Buyer", product="Alpha unique sale", quantity=2, unit_price=500, amount_paid=800))
        post(a, "/expenses", dict(expense_date=today.isoformat(), category="Labour", description="Alpha unique expense", amount=350, reference="A1"))
        post(a, "/expenses", dict(expense_date=month_start(today,-5).isoformat(), category="Other", description="Old expense", amount=100))
        post(b, "/sales", dict(sale_date=today.isoformat(), sale_type="Other", buyer="Buyer", product="Beta private sale", quantity=1, unit_price=9000, amount_paid=9000))
        post(a, "/crops", dict(crop="Alpha chillies", planting_date=(today-timedelta(days=20)).isoformat(), duration_days=30, status="Growing", area_ha=1))
        post(a, "/livestock", dict(batch_name="Alpha goats", species="Goat", male_count=2, female_count=3, status="Active"))
        post(a, "/inventory", dict(item_name="Alpha seed", opening_qty=1, min_stock_level=2, item_type="Consumable"))
        dashboard=a.get("/?months=3")
        self.assertEqual(dashboard.status_code,200)
        for expected in ("P1,000.00","P800.00","P350.00","P450.00","Alpha chillies","Alpha seed","Goat"):
            self.assertIn(expected, dashboard.text)
        self.assertNotIn("Beta private sale", dashboard.text)
        self.assertNotIn("P9,000.00", dashboard.text)
        report=a.get("/reports?months=6")
        self.assertIn("P350.00", a.get("/reports?months=3").text)
        self.assertIn("P450.00", report.text)
        self.assertIn("Not recorded", b.get("/reports").text)
        export=a.get("/reports/transactions.csv?months=3")
        self.assertIn("Alpha unique sale", export.text)
        self.assertIn("Alpha unique expense", export.text)
        self.assertNotIn("Old expense", export.text)
        self.assertNotIn("Beta private sale", export.text)
        self.assertIn("no-store", export.headers["Cache-Control"])
        post(a, "/expenses", dict(expense_date=today.isoformat(), category="Other", description="=1+1", amount=1))
        self.assertIn("'=1+1", a.get("/reports/transactions.csv").text)
        self.assertNotIn("Alpha unique sale", b.get("/reports/transactions.csv").text)
        for path in ["/", "/reports", "/plots", "/crops", "/harvests", "/sales", "/expenses", "/livestock", "/inventory", "/water", "/incidents", "/help", "/admin/master-data", "/admin/users", "/admin/farm", "/account", "/static/premium.css", "/sw.js", "/health"]:
            self.assertEqual(a.get(path).status_code, 200, path)
        # Verify role-gated switching and report isolation for one user with two memberships.
        with SessionLocal() as db:
            user=db.query(User).filter_by(email="alpha@example.invalid").first()
            beta=db.query(Farm).filter_by(name="Beta Farm").first()
            db.add(FarmMembership(user_id=user.id,farm_id=beta.id,role="Viewer",active=1))
            beta_id=beta.id
            db.commit()
        post(a,"/switch-farm",dict(farm_id=beta_id))
        self.assertIn("Beta private sale",a.get("/reports/transactions.csv").text)
        self.assertNotIn("Alpha unique sale",a.get("/reports/transactions.csv").text)
        self.assertEqual(a.post("/expenses",data={},follow_redirects=False).status_code,403)
        print("PASS: existing modules, real form writes, finance totals, period filter, CSV formula safety, alerts, permissions, and two-farm isolation")


if __name__ == "__main__":
    unittest.main()
