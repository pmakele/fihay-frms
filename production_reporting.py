"""Farm reporting catalogue. Fixed reports, explicit column lists and feature gates.

All queries are scoped to the selected farm, including lookup dictionaries.
Snapshots represent the current register, not reconstructed historical balances.
"""
from dataclasses import dataclass
from datetime import date
from farm_analytics import month_start
from animal_monitoring import monitoring

METRICS = {
    "Feed used": ("kg", None),
    "Water used": ("litre", None),
    "Individual weight": ("kg", None),
    "Group average weight": ("kg", None),
    "Eggs collected": ("egg", {"chicken", "turkey", "guinea fowl", "duck", "quail", "poultry"}),
    "Eggs set for incubation": ("egg", {"chicken", "turkey", "guinea fowl", "duck", "quail", "poultry"}),
    "Milk collected": ("litre", {"cow", "cattle", "goat", "sheep"}),
}
EVENT_CATEGORIES = {
    "breeding": ("Mating", "Pregnancy", "Birth"),
    "health": ("Vaccination", "Deworming", "Sickness", "Treatment", "Recovery"),
    "movements": ("Purchase", "Birth", "Death", "Sale", "Transfer In", "Transfer Out"),
}
TABS = ("overview", "animals", "breeding", "health", "production", "movements")

@dataclass(frozen=True)
class Report:
    title: str
    category: str
    model: str
    date_field: str | None
    columns: tuple
    feature: str = "reports"
    predicate: tuple | None = None
    manager: bool = False
    description: str = ""

def rpt(title, category, model, when, columns, **kw):
    return Report(title, category, model, when, tuple(tuple(p.split(":", 1)) for p in columns.split("|")), **kw)

REPORTS = {
    "plots": rpt("Land and plots","Crop production","Plot",None,"Plot:name|Area (ha):area_ha|Land use:land_use|Irrigation:irrigation_method|Notes:notes"),
    "crop-cycles": rpt("Crop cycle register","Crop production","CropCycle",None,"Crop:crop|Variety:variety|Plot:@plot_id|Area (ha):area_ha|Planting date:planting_date|Expected harvest:expected_harvest_date|Status:status|Notes:notes"),
    "crop-monitoring": rpt("Crop growth and field inspections","Crop production","CropWeeklyUpdate","update_date","Date:update_date|Crop cycle:@crop_cycle_id|Growth stage:growth_stage|Condition:crop_condition|Pests / disease:pests_diseases|Action:action_taken|Notes:notes"),
    "crop-inputs": rpt("Fertiliser and pesticide applications","Crop production","CropApplication","application_date","Date:application_date|Crop cycle:@crop_cycle_id|Type:application_type|Product:product|Quantity:quantity|Unit:unit|Rate:rate|Method:method|Reason:reason|Notes:notes"),
    "harvests": rpt("Harvest and marketable yield","Crop production","Harvest","harvest_date","Date:harvest_date|Crop cycle:@crop_cycle_id|Harvested:quantity_harvested|Rejected:reject_qty|Marketable:marketable_qty|Unit:unit|Grade:grade|Notes:notes"),
    "produce-stock": rpt("Produce stock movements","Crop production","ProduceMovement","movement_date","Date:movement_date|Crop cycle:@crop_cycle_id|Movement:movement_type|Change:quantity_change|Unit:unit|Reference:reference|Notes:notes"),
    "herd": rpt("Herd and flock inventory","Animal production","Livestock",None,"Group:batch_name|Species:species|Breed:breed|Opening date:acquisition_date|Opening head:quantity|Male:current_male|Female:current_female|Unsexed:current_unknown|Current head:current_total|Status:status|Notes:notes",description="Opening balances plus recorded stock movements; includes closed groups."),
    "animals": rpt("Individual animal register","Animal production","LivestockAnimal",None,"Group:@group_id|Animal ID:animal_code|Sex:sex|Born / acquired:birth_or_acquired_date|Status:status|Reproductive status:pregnancy_status|Last mating:mating_date|Expected birth:expected_birth_date|Last birth:last_birth_date|Dam:dam|Sire:sire|Notes:notes"),
    "breeding": rpt("Breeding and birth history","Animal production","LivestockEvent","event_date","Date:event_date|Group:@group_id|Animal:@animal_id|Event:event_type|Mating:mating_date|Expected birth:expected_birth_date|Male offspring:birth_male|Female offspring:birth_female|Unsexed offspring:birth_unknown|Outcome:outcome_status|Notes:notes",predicate=("event_type", EVENT_CATEGORIES["breeding"])),
    "health": rpt("Animal health and treatment","Animal production","LivestockEvent","event_date","Date:event_date|Group:@group_id|Animal:@animal_id|Event:event_type|Symptoms / diagnosis:symptoms_diagnosis|Product:product_or_medicine|Dosage:dosage|Provider:provider|Next follow-up:next_due_date|Outcome:outcome_status|Notes:notes",predicate=("event_type",EVENT_CATEGORIES["health"])),
    "movements": rpt("Animal births, losses and movements","Animal production","LivestockEvent","event_date","Date:event_date|Group:@group_id|Animal:@animal_id|Movement:event_type|Total change:quantity_change|Male change:male_change|Female change:female_change|Unsexed change:unknown_change|Cause of death:cause_of_death|Notes:notes",predicate=("event_type",EVENT_CATEGORIES["movements"])),
    "mortality": rpt("Mortality register","Animal production","LivestockEvent","event_date","Date:event_date|Group:@group_id|Animal:@animal_id|Head lost:quantity|Sex:affected_sex|Cause:cause_of_death|Notes:notes",predicate=("event_type",("Death",))),
    "production": rpt("Animal production measurements","Animal production","LivestockProductionRecord","record_date","Date:record_date|Group:@group_id|Animal:@animal_id|Measurement:metric|Value:value|Unit:unit|Notes:notes",description="Recorded feed, water, weight, eggs and milk. Weight observations are not summed."),
    "sales": rpt("Sales and outstanding amounts","Finance","Sale","sale_date","Date:sale_date|Type:sale_type|Buyer:buyer|Product:product|Crop cycle:@crop_cycle_id|Animal group:@livestock_group_id|Quantity:quantity|Unit:unit|Unit price (BWP):unit_price|Sale total (BWP):total|Paid (BWP):amount_paid|Outstanding (BWP):balance|Reference:reference"),
    "expenses": rpt("Expense and receipt register","Finance","Expense","expense_date","Date:expense_date|Category:category|Description:description|Crop cycle:@crop_cycle_id|Supplier:supplier|Amount (BWP):amount|Payment method:payment_method|Reference:reference|Receipt:receipt_original_name|Notes:notes"),
    "inventory": rpt("Inventory and equipment register","Operations","InventoryItem",None,"Item:item_name|Category:category|Type:item_type|Location:location|Condition:condition|Current quantity:current_qty|Available:available_qty|Minimum:min_stock_level|Unit:unit|Next service:next_service_date|Notes:notes",feature="operations"),
    "inventory-movements": rpt("Inventory transactions","Operations","InventoryTransaction","transaction_date","Date:transaction_date|Item:@item_id|Type:transaction_type|Quantity:quantity|Stock change:quantity_change|Issued to:issued_to|Location:from_to_location|Reference:reference|Notes:notes",feature="operations"),
    "water": rpt("Water resources register","Operations","WaterSource",None,"Source:name|Type:source_type|Yield (m³/h):yield_m3_hr|Storage (litres):storage_litres|Status:status|Notes:notes",feature="operations"),
    "incidents": rpt("Incidents and corrective action","Operations","Incident","incident_date","Date:incident_date|Category:category|Severity:severity|Title:title|Description:description|Crop cycle:@crop_cycle_id|Animal group:@livestock_group_id|Immediate action:immediate_action|Follow-up:follow_up_action|Responsible:responsible_person|Status:status|Resolved:resolution_date|Estimated loss (BWP):cost_loss_estimate|Lessons:lessons_learned",feature="operations"),
    "employees": rpt("Employee register","Workforce","Employee",None,"Code:employee_code|Employee:full_name|Role:job_role|Start:start_date|Employment type:employment_type|Status:status",feature="employees",manager=True),
    "tasks": rpt("Work assignments and completion","Workforce","EmployeeTask","due_date","Due date:due_date|Employee:@employee_id|Task:title|Status:status|Notes:notes",feature="employees",manager=True),
    "attendance": rpt("Attendance and hours worked","Workforce","AttendanceEntry","work_date","Date:work_date|Employee:@employee_id|Status:status|Minutes:minutes|Hours:hours|Notes:notes",feature="wages",manager=True),
    "wages": rpt("Wage receipts and signature status","Workforce","WagePayment","payment_date","Payment date:payment_date|Employee:employee_name|Period start:period_start|Period end:period_end|Amount (BWP):amount_bwp|Method:method|Receipt:receipt_reference|Payment reference:payment_reference|Status:state|Signed date:signed_at",feature="wages",manager=True,description="Includes voided and unsigned records, marked by status. No signatures or private contact details exported."),
}

# Dedicated management summaries, not simply another export of the event register.
REPORTS.update({
    "herd-performance": rpt("Herd production scorecard","Animal production","@herd","event_date","Group:group|Species:species|Current group status:status|Opening head (period):opening|New opening stock:added|Births:births|Deaths:deaths|Purchases:purchases|Sold:sold|Transfers in:in|Transfers out:out|Closing head (period):closing",description="Calculated from recorded opening stock and dated movements. Groups without an opening date are assumed to predate the reporting period. New opening stock is shown separately from purchases."),
    "breeding-calendar": rpt("Expected births and breeding calendar","Animal production","@breeding",None,"Due date:due|Group:group|Animal ID:animal|Status:status|Timing:timing",description="Current recorded breeding status; includes overdue expected dates."),
    "health-calendar": rpt("Health follow-ups and overdue care","Animal production","@care",None,"Follow-up due:due|Group:group|Animal:animal|Activity:type|Product:product|Timing:timing",description="Current follow-ups due in the next 30 days or overdue; superseded records and completed illness follow-ups are excluded."),
    "production-totals": rpt("Feed, water, output and weight summary","Animal production","@production","record_date","Group:group|Measurement:metric|Number of observations:count|Unit:unit|Total (inputs / outputs):total|Latest recorded weight:latest|Latest date:last",description="Totals exclude weights, which are observations. For individually tracked weights, see the individual production log."),
    "crop-yield": rpt("Harvest totals by crop and unit","Crop production","@harvest","harvest_date","Crop cycle:crop|Unit:unit|Harvested:harvested|Marketable:marketable|Rejected:rejected|Harvest records:records",description="Quantities are grouped by crop cycle and unit; unlike units are not added together."),
    "animal-activity": rpt("All animal activity history","Animal production","LivestockEvent","event_date","Date:event_date|Group:@group_id|Animal:@animal_id|Event:event_type|Headcount change:quantity_change|Product:product_or_medicine|Diagnosis:symptoms_diagnosis|Next due:next_due_date|Outcome:outcome_status|Notes:notes",description="Includes historical event types and custom activity labels."),
    "knowledge": rpt("Farm knowledge and lessons learned","Operations","KnowledgeArticle",None,"Title:title|Category:category|Content:body|Tags:tags|Active (1=yes):active",feature="operations"),
})


LOOKUPS = {
    "group_id": ("Livestock","batch_name"),
    "livestock_group_id": ("Livestock","batch_name"),
    "animal_id": ("LivestockAnimal","animal_code"),
    "plot_id": ("Plot","name"),
    "crop_cycle_id": ("CropCycle","label"),
    "item_id": ("InventoryItem","item_name"),
    "employee_id": ("Employee","full_name"),
}

def permitted(report, plan, role, allowed):
    return allowed(plan, "reports") and allowed(plan, report.feature) and (not report.manager or role in {"Owner", "Manager", "Platform Admin"})

def report_rows(db, models, report, fid, start, end, group_id=None):
    if report.model.startswith("@"):
        return derived_rows(db,models,report,fid,start,end,group_id)
    model = models[report.model]
    query = db.query(model).filter(model.farm_id == fid)
    if report.date_field:
        col = getattr(model, report.date_field)
        query = query.filter(col >= start, col <= end).order_by(col.desc(), model.id.desc())
    else:
        query = query.order_by(model.id)
    if report.predicate:
        col, choices = report.predicate
        query = query.filter(getattr(model,col).in_(choices))
    if group_id is not None and report.category == "Animal production":
        query = query.filter((model.id if report.model=="Livestock" else model.group_id)==group_id)
    lookups = {}
    for _, key in report.columns:
        if key.startswith("@"):
            field = key[1:]
            name, label = LOOKUPS[field]
            target = models[name]
            lookups[field] = {r.id:getattr(r,label) for r in db.query(target).filter(target.farm_id==fid).all()}
    def value(row, key):
        if key.startswith("@"):
            field = key[1:]
            return lookups[field].get(getattr(row,field), "")
        if key=="hours":
            return round(row.minutes/60, 2)
        if key=="amount_bwp":
            return round(row.amount_cents/100, 2)
        item = getattr(row,key)
        return item() if callable(item) else item
    return [tuple(value(row,k) for _,k in report.columns) for row in query.all()]

def period(today, start=None, end=None):
    start = start or month_start(today,-5)
    end = end or today
    if start > end:
        raise ValueError("Start date must be on or before end date.")
    return start, end


def derived_rows(db,models,report,fid,start,end,group_id):
    def scoped(name):
        model=models[name]
        return db.query(model).filter(model.farm_id==fid)
    if report.model=="@harvest":
        H=models["Harvest"]
        crops={c.id:c.label for c in scoped("CropCycle").all()}
        buckets={}
        for h in scoped("Harvest").filter(H.harvest_date.between(start,end)).all():
            k=(h.crop_cycle_id,h.unit)
            b=buckets.setdefault(k,[0,0,0,0])
            b[0]+=h.quantity_harvested or 0; b[1]+=h.marketable_qty or 0; b[2]+=h.reject_qty or 0; b[3]+=1
        return [(crops.get(k[0],""),k[1],*v) for k,v in buckets.items()]
    groups=scoped("Livestock")
    if group_id is not None:
        groups=groups.filter(models["Livestock"].id==group_id)
    groups=groups.order_by(models["Livestock"].batch_name).all()
    if report.model=="@herd":
        rows=[]
        for g in groups:
            if g.acquisition_date and g.acquisition_date>end:
                continue
            opening=(g.quantity or 0) if not g.acquisition_date or g.acquisition_date<start else 0
            opening+=sum(e.quantity_change or 0 for e in g.events if e.event_date<start)
            counts={k:0 for k in EVENT_CATEGORIES["movements"]}
            for e in g.events:
                if start<=e.event_date<=end and e.event_type in counts:
                    counts[e.event_type]+=abs(e.quantity_change or 0)
            added=(g.quantity or 0) if g.acquisition_date and start<=g.acquisition_date<=end else 0
            # Opening records entered during the period are treated as acquisitions,
            # but are identified in the report description (not financial purchases).
            closing=opening+added+sum(e.quantity_change or 0 for e in g.events if start<=e.event_date<=end)
            rows.append((g.batch_name,g.species,g.status,opening,added,counts["Birth"],counts["Death"],
                         counts["Purchase"],counts["Sale"],counts["Transfer In"],counts["Transfer Out"],closing))
        return rows
    if report.model in ("@breeding","@care"):
        today=date.today()
        items=monitoring(groups,today)["expected" if report.model=="@breeding" else "care"]
        def timing(x): return "Overdue" if x["due"]<today else "Due today" if x["due"]==today else "Upcoming"
        if report.model=="@breeding":
            return [(x["due"],x["group"],x["animal"],x["status"],timing(x)) for x in items]
        return [(x["due"],x["group"],x["animal"],x["type"],x["product"],timing(x)) for x in items]
    if report.model=="@production":
        P=models["LivestockProductionRecord"]
        names={g.id:g.batch_name for g in groups}
        animals={a.id:a.animal_code for a in scoped("LivestockAnimal").all()}
        buckets={}
        for r in scoped("LivestockProductionRecord").filter(P.record_date.between(start,end),P.group_id.in_(names)).order_by(P.record_date,P.id).all():
            k=(r.group_id,r.metric,r.unit,r.animal_id)
            b=buckets.setdefault(k,[0,0,None,None]); b[0]+=1
            if r.metric in ("Individual weight","Group average weight"):
                b[2]=r.value
            else:
                b[1]+=r.value
            b[3]=r.record_date
        return [(names[k[0]]+(" / "+animals.get(k[3],"") if k[3] else ""),k[1],v[0],k[2],None if v[2] is not None else v[1],v[2],v[3]) for k,v in buckets.items()]
    raise ValueError("Unknown derived report")
