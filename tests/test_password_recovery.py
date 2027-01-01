"""Recovery integration tests on a disposable database; never a production database."""
import os
import json
import secrets
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

temp = tempfile.TemporaryDirectory(prefix="fihay-recovery-")
os.environ["DATA_DIR"] = temp.name
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(temp.name) / "recovery.db")
os.environ["SECRET_KEY"] = "test-only-recovery-secret"
os.environ["COOKIE_SECURE"] = "0"
os.environ["ALLOW_REGISTRATION"] = "1"
for k in ("ADMIN_EMAIL", "ADMIN_PASSWORD", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "MAIL_PROVIDER", "BREVO_API_KEY", "BREVO_FROM_EMAIL"):
    os.environ.pop(k, None)

from secure_test_client import SecureTestClient as TestClient
from app import app, SessionLocal, PasswordResetToken, User, Farm, FarmMembership
from password_recovery import token_digest, credential_version, recovery_url, mail_configured, send_email


class RecoveryTests(unittest.TestCase):
    def test_brevo_transport(self):
        with patch.dict(os.environ, {"MAIL_PROVIDER": "brevo"}):
            self.assertFalse(mail_configured())
            with patch.dict(os.environ, {
                "BREVO_API_KEY": "test-not-a-real-key",
                "BREVO_FROM_EMAIL": "sender@example.invalid",
                "BREVO_FROM_NAME": "FiHay Test",
            }), patch("password_recovery.urlopen") as send:
                self.assertTrue(mail_configured())
                response = send.return_value.__enter__.return_value
                response.status = 201
                response.read.side_effect = lambda: b'{"messageId":"test-id"}'
                send_email("recipient@example.invalid", "Test subject", "Test message")
                request = send.call_args.args[0]
                self.assertEqual(request.full_url, "https://api.brevo.com/v3/smtp/email")
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(request.get_header("Api-key"), "test-not-a-real-key")
                self.assertEqual(send.call_args.kwargs["timeout"], 12)
                payload = json.loads(request.data)
                self.assertEqual(payload["sender"], {"email": "sender@example.invalid", "name": "FiHay Test"})
                self.assertEqual(payload["to"], [{"email": "recipient@example.invalid"}])
                self.assertEqual(payload["subject"], "Test subject")
                self.assertEqual(payload["textContent"], "Test message")
                response.status = 400
                with self.assertRaises(RuntimeError):
                    send_email("recipient@example.invalid", "Test subject", "Test message")
            self.assertFalse(mail_configured())
        print("PASS: Brevo HTTPS API configuration, authenticated POST payload, success and failure handling (mocked).")

    def test_recovery(self):
        owner, other, anonymous = TestClient(app), TestClient(app), TestClient(app)
        old_password = "old-local-password"
        new_password = "new-local-password"
        data = dict(full_name="Local test owner", email="owner@example.invalid", password=old_password,
                    farm_name="Original farm", location="Test", total_area_ha=5)
        self.assertEqual(owner.post("/register", data=data, follow_redirects=False).status_code, 303)
        self.assertEqual(other.post("/login", data={"email":data["email"],"password":old_password}, follow_redirects=False).status_code,303)
        self.assertEqual(owner.get("/").status_code,200)
        with SessionLocal() as db:
            user = db.query(User).filter_by(email=data["email"]).one()
            second = Farm(name="Demo farm", total_area_ha=12)
            db.add(second);db.flush()
            db.add(FarmMembership(user_id=user.id,farm_id=second.id,role="Owner",active=1))
            db.commit()
            uid=user.id
            def issue(expires, version=None):
                raw=secrets.token_urlsafe(32)
                db.add(PasswordResetToken(user_id=uid,token_digest=token_digest(raw),
                    credential_version=version or credential_version(user.password_hash),
                    created_at=datetime.utcnow(),expires_at=expires))
                db.commit()
                return raw
            valid=issue(datetime.utcnow()+timedelta(minutes=30))
            expired=issue(datetime.utcnow()-timedelta(minutes=1))
            extra=issue(datetime.utcnow()+timedelta(minutes=30))
        page=anonymous.get("/forgot-password")
        self.assertEqual(page.status_code,200)
        self.assertIn("Automated recovery email is not enabled yet",page.text)
        self.assertEqual(page.headers.get("Cache-Control"),"no-store")
        found=anonymous.post("/forgot-password",data={"email":data["email"]})
        absent=anonymous.post("/forgot-password",data={"email":"unknown@example.invalid"})
        self.assertEqual(found.text,absent.text)
        def recover(token,password=new_password,confirm=new_password):
            return anonymous.post("/reset-password",data=dict(token=token,password=password,confirm_password=confirm),follow_redirects=False)
        self.assertEqual(recover(expired).status_code,400)
        self.assertEqual(recover(secrets.token_urlsafe(32)).status_code,400)
        self.assertEqual(recover(valid,confirm="different").status_code,400)
        self.assertEqual(owner.get("/").status_code,200)
        response=recover(valid)
        self.assertEqual(response.status_code,303,response.text)
        self.assertEqual(response.headers["location"],"/login?recovered=1")
        self.assertEqual(recover(valid).status_code,400)
        self.assertEqual(recover(extra).status_code,400)
        self.assertEqual(other.get("/",follow_redirects=False).status_code,303)
        self.assertEqual(owner.get("/",follow_redirects=False).status_code,303)
        self.assertEqual(anonymous.post("/login",data={"email":data["email"],"password":old_password},follow_redirects=False).status_code,400)
        self.assertEqual(anonymous.get("/login?recovered=1").status_code,200)
        self.assertIn("Password changed successfully",anonymous.get("/login?recovered=1").text)
        self.assertEqual(anonymous.post("/login",data={"email":data["email"],"password":new_password},follow_redirects=False).status_code,303)
        dash=anonymous.get("/")
        self.assertEqual(dash.status_code,200)
        self.assertIn("Original farm",dash.text)
        self.assertIn("Demo farm",dash.text)
        self.assertEqual(anonymous.get("/reports").status_code,200)
        self.assertIn("reset-password#",recovery_url(valid))
        # Configured email recovery uses registered address only and does not enumerate accounts.
        # Create a fresh account, since the first account has 3 recently issued reset tokens.
        account=TestClient(app)
        new_email="mail-demo@example.invalid"
        data.update(email=new_email,farm_name="Mail demo")
        self.assertEqual(account.post("/register",data=data,follow_redirects=False).status_code,303)
        with patch.dict(os.environ,{"SMTP_HOST":"test.invalid","SMTP_FROM":"noreply@example.invalid"}), patch("app.send_email") as send:
            for email in [new_email,new_email,"absent@example.invalid"]:
                response=TestClient(app).post("/forgot-password",data={"email":email})
                self.assertEqual(response.status_code,200)
            self.assertEqual(send.call_count,1)
            self.assertEqual(send.call_args.args[0],new_email)
            body = send.call_args.args[2]
            self.assertIn("/reset-password", body)
            self.assertNotIn("/reset-password#", body)
            code = body.split("expires in 30 minutes):\n\n", 1)[1].split("\n", 1)[0]
            self.assertEqual(len(code), 43)
            with SessionLocal() as db:
                self.assertIsNotNone(db.query(PasswordResetToken).filter_by(token_digest=token_digest(code)).first())
            self.assertEqual(recover(code).status_code,303)
        print("PASS: safe reset links, consistent recovery response, expiry, one-time use, confirmation, old session invalidation, password replacement, preserved memberships and mail throttling.")


if __name__=="__main__":
    unittest.main()
