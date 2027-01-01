"""End-to-end tests using independent synthetic farms, no client records."""
import os
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path
from uuid import uuid4
tmp=tempfile.TemporaryDirectory(prefix="fihay-brochure-")
os.environ.update(DATA_DIR=tmp.name,DATABASE_URL="sqlite:///"+str(Path(tmp.name)/"test.db"),SECRET_KEY="local-test-only-not-for-production",COOKIE_SECURE="0",ALLOW_REGISTRATION="1")
for key in ("ADMIN_EMAIL","ADMIN_PASSWORD","RENDER","FIHAY_ENV"):os.environ.pop(key,None)
# Only a disposable, loopback test DB is accepted. Never point tests at Neon.
if os.getenv("FIHAY_TEST_DATABASE_URL"):
    from urllib.parse import urlparse
    test_url=os.environ["FIHAY_TEST_DATABASE_URL"]
    parsed=urlparse(test_url)
    if parsed.hostname not in {"localhost","127.0.0.1"} or parsed.path!="/fihay_test":
        raise RuntimeError("PostgreSQL tests require a disposable local database named fihay_test")
    os.environ["DATABASE_URL"]=test_url
    print("Testing against a disposable local PostgreSQL database.")
from secure_test_client import SecureTestClient
from app import app,SessionLocal,Subscription,SubscriptionFarm,User,Farm,Employee,WagePayment,AttendanceEntry,EmployeeTask,FarmMembership
from commercial import next_period
TODAY=date.today().isoformat()
SIGN="[[[0.1,0.2],[0.3,0.5],[0.6,0.3]]]"

class BrochureIntegration(unittest.TestCase):
    def register(self,c,name):
        r=c.post("/register",data={"full_name":name,"email":name+"@example.invalid","password":"synthetic-password","farm_name":name},follow_redirects=False)
        self.assertEqual(r.status_code,303,r.text)
        with SessionLocal() as db:
            owner=db.query(User).filter_by(email=name+"@example.invalid").one()
            sub=db.query(Subscription).filter_by(owner_id=owner.id).one()
            farm=db.query(SubscriptionFarm).filter_by(subscription_id=sub.id).one()
            self.assertEqual(sub.plan,"Professional");self.assertEqual(sub.status,"trial")
            self.assertEqual(sub.expires_on,next_period(date.today()))
            return sub.id,farm.farm_id,owner.id
    def post(self,c,path,data,code=303):
        r=c.post(path,data=data,follow_redirects=False)
        self.assertEqual(r.status_code,code,f"{path}: {r.text[:1000]}")
        return r
    def test_brochure_acceptance(self):
        a,b=SecureTestClient(app),SecureTestClient(app)
        sid,fid,uid=self.register(a,"alpha")
        bsid,bfid,buid=self.register(b,"bravo")
        self.assertIn("free trial",a.get("/subscription").text)
        self.assertIn("P1,440",a.get("/subscription").text)
        self.assertIn("P7,200",a.get("/subscription").text)
        self.post(a,"/subscription/request",{"plan":"Standard","billing":"annual"})
        self.assertIn("Request sent",a.get("/subscription").text)
        # New employee and task.
        e={"employee_code":"EMP-001","full_name":"Synthetic Worker","phone":"70000000","job_role":"Field worker","start_date":TODAY}
        self.post(a,"/employees",e)
        with SessionLocal() as db: eid=db.query(Employee).filter_by(farm_id=fid).one().id
        self.assertEqual(a.get(f"/employees/{eid}").status_code,200)
        self.assertEqual(b.get(f"/employees/{eid}").status_code,404)
        self.assertNotIn("Synthetic Worker",b.get("/employees").text)
        self.post(b,f"/employees/{eid}/tasks",{"title":"Other farm","due_date":TODAY},404)
        self.post(a,f"/employees/{eid}/tasks",{"title":"Irrigate beds","due_date":TODAY})
        with SessionLocal() as db: tid=db.query(EmployeeTask).filter_by(employee_id=eid).one().id
        self.post(a,f"/employees/{eid}/tasks/{tid}/status",{"status":"Completed"})
        self.post(a,f"/employees/{eid}/attendance",{"work_date":TODAY,"minutes":480,"status":"Present"})
        self.post(a,f"/employees/{eid}/attendance",{"work_date":TODAY,"minutes":450,"status":"Present"})
        self.post(a,f"/employees/{eid}/attendance",{"work_date":TODAY,"minutes":1441,"status":"Present"},400)
        with SessionLocal() as db:self.assertEqual(db.query(AttendanceEntry).filter_by(employee_id=eid).one().minutes,450)
        # Create immutable receipt, confirm only when paid, reject other farm and replays.
        wage={"receipt_reference":uuid4().hex,"period_start":TODAY,"period_end":TODAY,"payment_date":TODAY,"amount":"2000.25","method":"Cash"}
        receipt=self.post(a,f"/employees/{eid}/wages",wage).headers["location"]
        self.assertEqual(self.post(a,f"/employees/{eid}/wages",wage).headers["location"],receipt)
        self.assertIn("P2,000.25",a.get(receipt).text)
        self.assertEqual(b.get(receipt).status_code,404)
        payload={"signer_name":"Synthetic Worker","signature":SIGN,"acknowledge":"yes"}
        self.post(b,receipt+"/sign",payload,404)
        self.post(a,receipt+"/sign",dict(payload,signature="[]"),400)
        self.post(a,receipt+"/sign",dict(payload,signer_name="Not Employee"),400)
        self.post(a,receipt+"/sign",dict(payload,acknowledge=""),400)
        self.post(a,receipt+"/sign",payload)
        self.assertIn("Worker signature",a.get(receipt).text)
        self.assertIn("Stored worker signature",a.get(receipt).text)
        self.post(a,receipt+"/sign",payload,409)
        self.post(a,receipt+"/void",{"reason":"No overwrite"},409)
        self.assertIn("2000.25",a.get("/employees/labour.csv").text)
        self.assertNotIn("Synthetic Worker",b.get("/employees/labour.csv").text)
        with SessionLocal() as db:
            w=db.query(WagePayment).filter_by(employee_id=eid).one()
            self.assertEqual(w.amount_cents,200025); self.assertEqual(w.signature,SIGN)
            self.assertIsNotNone(w.signed_at);self.assertEqual(w.witnessed_by,uid)
        # Package enforcement for new accounts: trial and limits, Standard and Lite.
        with SessionLocal() as db:
            sub=db.get(Subscription,sid);sub.plan="Standard";sub.status="active";db.commit()
        self.assertEqual(a.get("/reports").status_code,200)
        self.assertEqual(a.get("/employees").status_code,200)
        self.assertEqual(a.get("/inventory").status_code,403)
        self.assertEqual(a.get(receipt).status_code,403)
        self.post(a,"/onboarding",{"farm_name":"Over cap"},409)
        for i in (1,2):
            self.post(a,"/admin/users",{"full_name":f"Staff {i}","email":f"staff{i}@example.invalid","role":"Field Officer","temporary_password":"local-test-password"})
        self.post(a,"/admin/users",{"full_name":"Over limit","email":"extra@example.invalid","role":"Viewer","temporary_password":"local-test-password"},409)
        c=SecureTestClient(app)
        self.post(c,"/login",{"email":"staff1@example.invalid","password":"local-test-password"})
        self.assertEqual(c.get("/employees").status_code,403)
        with SessionLocal() as db:
            sub=db.get(Subscription,bsid);sub.plan="Lite";db.commit()
        self.assertEqual(b.get("/reports").status_code,403)
        self.assertEqual(b.get("/employees").status_code,403)
        self.assertEqual(b.get("/livestock/monitoring").status_code,200)
        self.post(b,"/admin/users",{"email":"no-seat@example.invalid","role":"Viewer","temporary_password":"local-test-password"},409)
        with SessionLocal() as db:
            sub=db.get(Subscription,bsid);sub.expires_on=date.today();db.commit()
        self.assertEqual(b.get("/livestock").status_code,200)
        self.post(b,"/livestock",{"batch_name":"Expired","species":"Goat"},403)
        self.post(b,"/subscription/request",{"plan":"Professional","billing":"monthly"})
        # Enterprise approval before signature.
        with SessionLocal() as db:
            sub=db.get(Subscription,sid);sub.plan="Enterprise";sub.custom_farms=2;sub.custom_users=3;db.commit()
        receipt2=self.post(a,f"/employees/{eid}/wages",dict(wage,receipt_reference=uuid4().hex,amount="250")).headers["location"]
        self.assertIn("Awaiting Owner approval",a.get(receipt2).text)
        self.post(a,receipt2+"/sign",payload,409)
        self.post(a,receipt2+"/approve",{})
        self.post(a,receipt2+"/sign",payload)
        self.assertIn("Worker signature",a.get(receipt2).text)
        self.post(a,"/onboarding",{"farm_name":"Alpha second farm"})
        self.assertIn("Alpha second farm",a.get("/employees/overview").text)
        self.post(a,"/onboarding",{"farm_name":"Beyond agreed enterprise limit"},409)
        self.assertIn("alpha",a.get("/employees/overview").text)
        self.assertNotIn("bravo",a.get("/employees/overview").text)
        # Platform activation is administrator-only; confirmed reference enables billing.
        self.post(a,f"/platform/subscriptions/{bfid}",{"plan":"Professional","billing":"annual","payment_reference":"TEST-001"},403)
        with SessionLocal() as db:
            user=db.get(User,uid);user.is_system_admin=1;db.commit()
        self.post(a,f"/platform/subscriptions/{bfid}",{"plan":"Professional","billing":"annual","payment_reference":"TEST-001"})
        with SessionLocal() as db:
            sub=db.get(Subscription,bsid);self.assertEqual(sub.status,"active");self.assertEqual(sub.expires_on,next_period(date.today(),12))
        self.assertEqual(b.get("/inventory").status_code,200)
        self.post(a,f"/platform/subscriptions/{bfid}",{"plan":"Enterprise","billing":"annual","payment_reference":"TEST-002"},400)
        self.post(a,f"/platform/subscriptions/{bfid}",{"plan":"Enterprise","billing":"annual","payment_reference":"TEST-002","custom_farms":4,"custom_users":8})
        self.assertIn("of 4 farms",b.get("/subscription").text)
        print("PASS: one-month trial, prices, plan requests, package routes, seat/farm caps, employee privacy, tasks, attendance, signed wage receipt, replay protection, enterprise approval, expiry and manual activation.")

if __name__=="__main__":unittest.main()
