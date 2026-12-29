import unittest
from datetime import date, timedelta
from types import SimpleNamespace as N
from animal_monitoring import monitoring

TODAY = date(2026, 12, 29)
def event(id, kind, quantity=0, offset=-1, animal=None, due=None, product=""):
    return N(id=id, event_type=kind, quantity_change=quantity, event_date=TODAY + timedelta(days=offset),
             animal_id=animal, next_due_date=due, product_or_medicine=product)

def group(id, name, status, qty, events, animals=()):
    return N(id=id, batch_name=name, species="Goat", status=status, quantity=qty, events=events, animals=animals)

class AnimalMonitoringTests(unittest.TestCase):
    def test_population_trends_and_breeding(self):
        a = N(id=7, status="Active", pregnancy_status="Pregnant", sex="Female",
              expected_birth_date=TODAY + timedelta(days=5), animal_code="G007")
        events = [event(1,"Birth",3), event(2,"Death",-1), event(3,"Sale",-2),
                  event(4,"Purchase",4),event(5,"Transfer In",1),
                  event(6,"Transfer Out",-2),event(7,"Birth",8,offset=1)]
        closed = group(2,"Closed","Closed",5,[event(8,"Sale",-5)])
        data=monitoring([group(1,"Breeders","Active",10,events,[a]),closed],TODAY,3)
        self.assertEqual(data["count"],13)
        self.assertEqual(data["totals"]["Birth"],3)
        self.assertEqual(data["totals"]["Death"],1)
        self.assertEqual(data["totals"]["Sale"],7)
        self.assertEqual(data["pregnant"],1)
        self.assertEqual(data["upcoming_births"],1)
        self.assertEqual(data["trend"][-1]["sales"],7)
        self.assertEqual(data["species"],[("Goat",13)])
    def test_due_dates_and_recovery(self):
        a=N(id=1,status="Active",pregnancy_status="Mated",sex="Female",expected_birth_date=TODAY-timedelta(days=1),animal_code="A")
        b=N(id=2,status="Sold",pregnancy_status="Pregnant",sex="Female",expected_birth_date=TODAY,animal_code="B")
        events=[event(1,"Vaccination",offset=-20,animal=1,due=TODAY-timedelta(days=2),product="V"),
                event(2,"Vaccination",offset=-3,animal=1,due=TODAY+timedelta(days=3),product="V"),
                event(3,"Treatment",offset=-4,animal=1,due=TODAY),
                event(4,"Recovery",offset=-1,animal=1),
                event(5,"Deworming",offset=-1,animal=2,due=TODAY),
                event(6,"Deworming",offset=-2,due=TODAY-timedelta(days=1))]
        data=monitoring([group(1,"Goats","Active",5,events,[a,b])],TODAY)
        self.assertEqual(data["tracked"],1)
        self.assertEqual(data["mated"],1)
        self.assertEqual(data["past_births"],1)
        self.assertEqual(len(data["care"]),2)
        self.assertEqual(data["overdue_care"],1)
        self.assertEqual(data["care"][0]["type"],"Deworming")
    def test_empty(self):
        d=monitoring([],TODAY,99)
        self.assertEqual(d["months"],6)
        self.assertEqual(d["count"],0)
        self.assertEqual(len(d["trend"]),6)
        self.assertEqual(d["care"],[])

if __name__=="__main__":
    unittest.main()
