"""Read-only, farm-scoped livestock indicators derived from recorded events."""
from datetime import timedelta
from farm_analytics import month_start

CARE_TYPES = {"Vaccination", "Deworming", "Sickness", "Treatment", "Recovery"}
MOVEMENT_TYPES = ("Birth", "Death", "Purchase", "Sale", "Transfer In", "Transfer Out")


def _qty(event):
    return abs(event.quantity_change or 0)


def monitoring(groups, today, months=6):
    """Summaries include recorded events through today; not biological estimates."""
    months = months if months in (3, 6, 12) else 6
    first = month_start(today, 1 - months)
    active = [g for g in groups if g.status == "Active"]
    cutoff = today + timedelta(days=30)
    totals = {t: 0 for t in MOVEMENT_TYPES}
    trend = []
    index = {}
    for i in range(1 - months, 1):
        d = month_start(today, i)
        bucket = dict(label=d.strftime("%b %y"), births=0, deaths=0, sales=0)
        trend.append(bucket)
        index[(d.year, d.month)] = bucket
    species = {}
    group_rows = []
    expected = []
    care = []
    tracked = pregnant = mated = 0
    for g in groups:
        events = [e for e in g.events if e.event_date and e.event_date <= today]
        figures = {t: 0 for t in MOVEMENT_TYPES}
        for e in events:
            if first <= e.event_date and e.event_type in figures:
                count = _qty(e)
                figures[e.event_type] += count
                totals[e.event_type] += count
                key = {"Birth": "births", "Death": "deaths", "Sale": "sales"}.get(e.event_type)
                if key:
                    index[(e.event_date.year, e.event_date.month)][key] += count
        current = max(0, (g.quantity or 0) + sum(e.quantity_change or 0 for e in events))
        row = dict(id=g.id, name=g.batch_name, species=g.species, status=g.status,
                   count=current, births=figures["Birth"], deaths=figures["Death"],
                   sales=figures["Sale"], purchases=figures["Purchase"],
                   transfers_in=figures["Transfer In"], transfers_out=figures["Transfer Out"],
                   pregnant=0, mated=0, tracked=0)
        if g.status == "Active":
            species[g.species] = species.get(g.species, 0) + current
            animals = {a.id: a for a in g.animals if a.status == "Active"}
            tracked += len(animals)
            row["tracked"] = len(animals)
            for a in animals.values():
                if a.pregnancy_status not in ("Pregnant", "Mated") or a.sex != "Female":
                    continue
                key = "pregnant" if a.pregnancy_status == "Pregnant" else "mated"
                row[key] += 1
                if a.expected_birth_date:
                    expected.append(dict(due=a.expected_birth_date, group=g.batch_name,
                                         group_id=g.id, animal=a.animal_code, status=a.pregnancy_status))
            pregnant += row["pregnant"]
            mated += row["mated"]
            # A later record of the same type/product supersedes the older due date.
            # Recovery closes the latest recorded illness follow-up for that animal/group.
            latest = {}
            for e in sorted(events, key=lambda x: (x.event_date, x.id)):
                if e.event_type not in CARE_TYPES:
                    continue
                if e.animal_id is not None and e.animal_id not in animals:
                    continue
                if e.event_type == "Recovery":
                    for k in list(latest):
                        if k[0] == e.animal_id and k[1] in ("Sickness", "Treatment"):
                            latest.pop(k)
                    continue
                product = (e.product_or_medicine or "").strip().lower()
                key = (e.animal_id, e.event_type, product)
                latest[key] = e
            for e in latest.values():
                if not e.next_due_date or e.next_due_date > cutoff:
                    continue
                a = animals.get(e.animal_id)
                care.append(dict(due=e.next_due_date, group=g.batch_name, group_id=g.id,
                                 animal=a.animal_code if a else "Group", type=e.event_type,
                                 product=e.product_or_medicine or ""))
        group_rows.append(row)
    expected.sort(key=lambda x: x["due"])
    care.sort(key=lambda x: x["due"])
    scale = max(1, *(max(t["births"], t["deaths"], t["sales"]) for t in trend))
    for t in trend:
        for key in ("births", "deaths", "sales"):
            t[key + "_width"] = t[key] * 100 / scale
    return dict(today=today, first=first, months=months, count=sum(species.values()),
                species=sorted(species.items()), group_count=len(active),
                tracked=tracked, pregnant=pregnant, mated=mated, totals=totals,
                group_rows=group_rows, trend=trend, expected=expected, care=care,
                upcoming_births=sum(x["due"] <= cutoff for x in expected),
                past_births=sum(x["due"] < today for x in expected),
                overdue_care=sum(x["due"] < today for x in care))
