"""Animal operations and cross-module reporting acceptance, disposable database only."""
import csv
import io
import os
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path

temp=tempfile.TemporaryDirectory(prefix="fihay-animal-report-")
os.environ.update(DATA_DIR=temp.name,DATABASE_URL="sqlite:///"+str(Path(temp.name)/"qa.db"),
    SECRET_KEY="disposable-test-secret",COOKIE_SECURE="0",ALLOW_REGISTRATION="1")
os.environ.pop("ADMIN_EMAIL",None)
os.environ.pop("ADMIN_PASSWORD",None)
from secure_test_client import SecureTestClient as Client
from app import app,SessionLocal,Livestock,LivestockAnimal,Subscription,Farm,FarmMembership,Sale,LivestockEvent,LivestockProductionRecord,User,subscription_for_farm
from production_reporting import REPORTS

class ProductionReportingQA(unittest.TestCase):
    def test_end_to_end(self):
        a,b=Client(app),Client(app)
        def post(c,path,body,expected=303):
            r=c.post(path,data=body,follow_redirects=False)
            self.assertEqual(r.status_code,expected,(path,r.text[:500]))
            return r
        for c,n in [(a,"Alpha"),(b,"Beta")]:
            post(c,"/register",dict(full_name=n,email=n+"-animal@example.invalid",password="qa-test-password",farm_name=n+" animal farm",location="QA",total_area_ha=2))
            post(c,"/livestock",dict(batch_name=n+" secret goats",species="Goat",female_count=5,male_count=2,unknown_count=0))
        post(a,"/livestock",dict(batch_name="QA chickens",species="Chicken",unknown_count=20))
        with SessionLocal() as db:
            g=db.query(Livestock).filter_by(batch_name="Alpha secret goats").one().id
            chicken=db.query(Livestock).filter_by(batch_name="QA chickens").one().id
            bg=db.query(Livestock).filter_by(batch_name="Beta secret goats").one().id
        root=f"/livestock/{g}"
        today=date.today().isoformat()
        self.assertIn("Animal production",a.get("/livestock").text)
        for tab in ["overview","animals","breeding","health","production","movements"]:
            self.assertEqual(a.get(root+"?tab="+tab).status_code,200,tab)
        post(a,root+"/animals",dict(animal_code="DEMO-DOE",sex="Female"))
        with SessionLocal() as db:
            aid=db.query(LivestockAnimal).filter_by(group_id=g).one().id
        post(a,root+"/events",dict(event_date=today,event_type="Mating",animal_id=aid,mating_date=today,expected_birth_date=(date.today()+timedelta(days=150)).isoformat()))
        post(a,root+"/events",dict(event_date=today,event_type="Pregnancy",animal_id=aid,expected_birth_date=(date.today()+timedelta(days=150)).isoformat()))
        self.assertIn("DEMO-DOE",a.get("/reports/catalogue/breeding-calendar").text)
        post(a,root+"/events",dict(event_date=today,event_type="Birth",animal_id=aid,birth_male=1,birth_female=2))
        post(a,root+"/events",dict(event_date=today,event_type="Vaccination",animal_id=aid,product_or_medicine="QA vaccine",next_due_date=(date.today()+timedelta(days=2)).isoformat()))
        self.assertIn("QA vaccine",a.get("/reports/catalogue/health-calendar").text)
        post(a,root+"/events",dict(event_date=today,event_type="Death",quantity=1,affected_sex="Male",cause_of_death="QA fictitious"))
        post(a,root+"/events",dict(event_date=today,event_type="Death",quantity=99,affected_sex="Female"),422)
        post(a,root+"/events",dict(event_date=today,event_type="Sale",quantity=1,affected_sex="Female"),422)
        post(a,root+"/production",dict(record_date=today,metric="Feed used",value=5.5,notes="=unsafe"))
        post(a,root+"/production",dict(record_date=today,metric="Individual weight",value=32,animal_id=aid))
        post(a,root+"/production",dict(record_date=today,metric="Individual weight",value=33,animal_id=aid))
        post(a,root+"/production",dict(record_date=today,metric="Eggs collected",value=2),422)
        post(a,f"/livestock/{chicken}/production",dict(record_date=today,metric="Eggs collected",value=12))
        post(a,f"/livestock/{chicken}/production",dict(record_date=today,metric="Eggs collected",value=1.2),422)
        post(b,root+"/production",dict(record_date=today,metric="Feed used",value=5),404)
        post(a,f"/livestock/{chicken}/production",dict(record_date=today,metric="Individual weight",value=5,animal_id=aid),404)
        with SessionLocal() as db:
            record_id=db.query(LivestockProductionRecord).filter_by(group_id=g,metric="Feed used").one().id
        self.assertIn("Correct measurement",a.get(f"{root}/production/{record_id}/edit").text)
        post(a,f"{root}/production/{record_id}/edit",dict(record_date=today,metric="Feed used",value=5.5,notes="=unsafe"))
        post(b,f"{root}/production/{record_id}/edit",dict(record_date=today,metric="Feed used",value=9),404)
        self.assertIn("Save measurement",a.get(root+"?tab=production").text)
        self.assertIn('selected',a.get("/sales?livestock_group_id="+str(g)).text)
        post(a,"/sales",dict(sale_date=today,sale_type="Livestock",buyer="QA buyer",livestock_group_id=g,livestock_sex="Female",quantity=1,unit="head",unit_price=200,amount_paid=100))
        with SessionLocal() as db:
            group=db.get(Livestock,g)
            self.assertEqual(group.current_total(),8)
            self.assertEqual(group.current_female(),6)
            self.assertEqual(group.current_male(),2)
            sale=db.query(Sale).filter_by(livestock_group_id=g).one()
            event_id=sale.livestock_event_id
            self.assertEqual(db.get(LivestockAnimal,aid).pregnancy_status,"Not Pregnant")
        self.assertEqual(a.get(f"{root}/events/{event_id}/edit").status_code,409)
        post(a,f"{root}/events/{event_id}/edit",dict(event_date=today,event_type="Death",quantity=1,affected_sex="Female"),409)
        for k,r in REPORTS.items():
            base="/reports/catalogue/"+k
            web=a.get(base); self.assertEqual(web.status_code,200,(k,web.text[:500]))
            export=a.get(base+"?format=csv")
            self.assertEqual(export.status_code,200,(k,export.text[:500]))
            self.assertTrue(export.headers["content-type"].startswith("text/csv"))
            self.assertNotIn("Beta secret",export.text)
            self.assertEqual(len(next(csv.reader(io.StringIO(export.text)))),len(r.columns),k)
        source=a.get("/reports/catalogue/production?format=csv&group_id="+str(g))
        self.assertIn("'=unsafe",source.text)
        self.assertNotIn("Eggs collected",source.text)
        self.assertNotIn("Alpha secret",b.get("/reports/catalogue/production?format=csv").text)
        self.assertEqual(b.get("/reports/catalogue/production?group_id="+str(g)).status_code,404)
        self.assertEqual(a.get("/reports/catalogue/production?group_id=").status_code,200)
        summary=a.get("/reports/catalogue/production-totals?format=csv&group_id="+str(g)).text
        self.assertIn("5.5",summary)
        self.assertIn("33.0",summary)
        self.assertNotIn("65.0",summary) # weight must not be added
        self.assertEqual(a.get("/reports/catalogue/production?start=2026-01-02&end=2026-01-01").status_code,422)
        # plan gates and role gates for report HTML AND CSV
        with SessionLocal() as db:
            farm=db.query(Farm).filter_by(name="Alpha animal farm").one()
            sub=subscription_for_farm(db,farm.id)
            sub.plan="Standard"; db.commit()
        self.assertEqual(a.get("/reports/catalogue/production?format=csv").status_code,200)
        self.assertEqual(a.get("/reports/catalogue/wages?format=csv").status_code,403)
        self.assertEqual(a.get("/reports/catalogue/inventory?format=csv").status_code,403)
        with SessionLocal() as db:
            sub=subscription_for_farm(db,farm.id); sub.plan="Lite"; db.commit()
        self.assertEqual(a.get("/reports/catalogue/production?format=csv").status_code,403)
        self.assertEqual(a.get(root+"?tab=production").status_code,200)
        with SessionLocal() as db:
            sub=subscription_for_farm(db,farm.id);sub.plan="Professional"
            member=db.query(FarmMembership).filter_by(farm_id=farm.id).one();member.role="Viewer";db.commit()
        self.assertEqual(a.get("/reports/catalogue/wages?format=csv").status_code,403)
        self.assertEqual(a.get("/reports/catalogue/employees").status_code,403)
        post(a,root+"/production",dict(record_date=today,metric="Feed used",value=2),403)
        print(f"PASS: six-step animal workspace, livestock stock and sale reconciliation, {len(REPORTS)} report HTML/CSV pairs, calendar/measurement aggregation, filtering, package/role checks and tenant isolation")

if __name__=="__main__":
    unittest.main()
