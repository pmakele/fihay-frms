"""Pure commercial policies; no billing provider or production database access."""
from calendar import monthrange
from datetime import date
from decimal import Decimal, InvalidOperation
import json
import math

PLANS = {
    "Lite": {"monthly":75, "annual":720, "farms":1, "users":1, "level":0},
    "Standard": {"monthly":150, "annual":1440, "farms":1, "users":3, "level":1},
    "Professional": {"monthly":350, "annual":3360, "farms":3, "users":5, "level":2},
    "Enterprise": {"monthly":750, "annual":7200, "farms":None, "users":None, "level":3},
}
FEATURE_LEVELS = {"reports":1,"employees":1,"operations":2,"wages":2,"multifarm":2,"approvals":3}
PAYMENT_METHODS = ("Cash","Bank transfer","Mobile money","Other")
EMPLOYMENT_STATUSES = ("Active","Seasonal","Inactive")
TASK_STATUSES = ("Assigned","In progress","Completed","Cancelled")

def allowed(plan, feature):
    # Unassigned existing workspaces retain current access until explicitly migrated.
    if plan == "Existing":
        return True
    return PLANS.get(plan, {"level":-1})["level"] >= FEATURE_LEVELS[feature]

def feature_for_path(path):
    if path == "/reports" or path.startswith("/reports/"):
        return "reports"
    if any(path == p or path.startswith(p+"/") for p in ("/inventory","/water","/incidents","/knowledge","/uploads/incidents")):
        return "operations"
    if path.startswith("/employees"):
        if any(segment in path.split("/") for segment in ("wages","attendance","labour.csv")):
            return "wages"
        return "employees"
    return None

def next_period(day, months=1):
    index=day.year*12+day.month-1+months
    year, month=divmod(index,12)
    return date(year,month+1,min(day.day,monthrange(year,month+1)[1]))

def cents_from_amount(value):
    try:
        n=Decimal(str(value))
        if not n.is_finite() or not (Decimal("0.01")<=n<=Decimal("10000000")):
            raise ValueError
        cents=n*100
        if cents!=cents.to_integral_value():
            raise ValueError
        return int(cents)
    except (InvalidOperation,TypeError,ValueError):
        raise ValueError("Enter a positive Botswana pula amount with at most two decimal places.")

def signature_from_json(value):
    """Bounded, normalized vector strokes; reject blank or malformed signatures.
    This is acknowledgement evidence, not a verified signing identity."""
    if not isinstance(value,str) or len(value)>65536:
        raise ValueError("Draw a signature before acknowledging payment.")
    try:
        strokes=json.loads(value)
        if not isinstance(strokes,list) or not 1<=len(strokes)<=30:
            raise ValueError
        points=0; distance=0.0; clean=[]
        for stroke in strokes:
            if not isinstance(stroke,list) or not 2<=len(stroke)<=1500:
                raise ValueError
            validated=[]
            for point in stroke:
                if not isinstance(point,list) or len(point)!=2 or not all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in point):
                    raise ValueError
                pt=[round(float(v),5) for v in point]
                if validated:
                    distance+=math.hypot(pt[0]-validated[-1][0],pt[1]-validated[-1][1])
                validated.append(pt)
                points+=1
                if points>3000:
                    raise ValueError
            clean.append(validated)
        if points<3 or distance<0.025:
            raise ValueError
        return json.dumps(clean,separators=(",",":"))
    except (TypeError,ValueError,OverflowError):
        raise ValueError("Draw a readable signature before acknowledging the payment.")

def signature_polylines(value):
    if not value:
        return []
    return [" ".join(f"{p[0]*560:.2f},{p[1]*180:.2f}" for p in line) for line in json.loads(signature_from_json(value))]
