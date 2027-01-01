"""Disposable synthetic SQLite records only; run independently from other suites."""
import os
import tempfile
import unittest
from pathlib import Path
tmp=tempfile.TemporaryDirectory(prefix="fihay-security-")
os.environ.update(DATA_DIR=tmp.name,DATABASE_URL="sqlite:///"+str(Path(tmp.name)/"security.db"),
                  SECRET_KEY="local-test-only-not-a-production-secret", COOKIE_SECURE="0", ALLOW_REGISTRATION="1")
for key in ("ADMIN_EMAIL","ADMIN_PASSWORD","RENDER","FIHAY_ENV"):
    os.environ.pop(key,None)
from fastapi.testclient import TestClient
from secure_test_client import SecureTestClient
from app import app, SessionLocal, Livestock, LivestockAnimal, User, FarmMembership

class SecurityIntegration(unittest.TestCase):
    def test_security_contract(self):
        a,b=SecureTestClient(app),SecureTestClient(app)
        for c,n in ((a,"alpha"),(b,"beta")):
            r=c.post("/register",data=dict(full_name=n,email=n+"@example.invalid",password="synthetic-test-pw",farm_name=n),follow_redirects=False)
            self.assertEqual(r.status_code,303,r.text)
        self.assertEqual(a.post("/livestock",data=dict(batch_name="A goats",species="Goat"),follow_redirects=False).status_code,303)
        with SessionLocal() as db:
            group_id=db.query(Livestock).filter_by(batch_name="A goats").one().id
        self.assertEqual(b.post(f"/livestock/{group_id}/animals",data={"animal_code":"other-farm"},follow_redirects=False).status_code,404)
        self.assertEqual(a.post(f"/livestock/{group_id}/animals",data={"animal_code":"own-farm"},follow_redirects=False).status_code,303)
        with SessionLocal() as db:
            self.assertEqual(db.query(LivestockAnimal).filter_by(animal_code="other-farm").count(),0)
            self.assertEqual(db.query(LivestockAnimal).filter_by(animal_code="own-farm").count(),1)
        self.assertEqual(a.post("/livestock",data={"batch_name":"Invalid","species":"Goat"},headers={"X-CSRF-Token":"bad"},follow_redirects=False).status_code,403)
        raw=TestClient(app)
        self.assertEqual(raw.post("/login",data={"email":"alpha@example.invalid","password":"synthetic-test-pw"},follow_redirects=False).status_code,403)
        headers=a.get("/").headers
        self.assertEqual(headers["X-Frame-Options"],"DENY")
        self.assertEqual(headers["X-Content-Type-Options"],"nosniff")
        self.assertIn("no-store",headers["Cache-Control"])
        with SessionLocal() as db:
            u=db.query(User).filter_by(email="beta@example.invalid").one()
            m=db.query(FarmMembership).filter_by(user_id=u.id).one()
            m.role="Manager"; db.commit()
        self.assertEqual(b.post("/admin/users",data={"email":"third@example.invalid","role":"Owner","temporary_password":"synthetic-test-pw"},follow_redirects=False).status_code,403)
        self.assertEqual(b.get("/admin/backup",follow_redirects=False).status_code,403)
        c=SecureTestClient(app)
        for _ in range(12):
            self.assertEqual(c.post("/login",data={"email":"rate-limit@example.invalid","password":"wrong"},follow_redirects=False).status_code,400)
        self.assertEqual(c.post("/login",data={"email":"rate-limit@example.invalid","password":"wrong"},follow_redirects=False).status_code,429)
        print("PASS: two-farm ownership, legitimate animal entry, CSRF, headers, Manager access limits, login rate limiting.")

if __name__=="__main__":
    unittest.main()
