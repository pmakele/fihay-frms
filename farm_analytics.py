"""Financial summaries using existing, farm-scoped sales and expense records.

Amounts paid are attributed to the original sale date: no payment ledger exists yet.
They are not dated bank transactions or audited cash flow.
"""
from datetime import date
from calendar import month_abbr


def month_start(today, offset=0):
    index = today.year * 12 + today.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1)


def summary(sales, expenses, today, months=6):
    months = months if months in (3, 6, 12) else 6
    first = month_start(today, 1 - months)
    sales = [s for s in sales if first <= s.sale_date <= today]
    expenses = [e for e in expenses if first <= e.expense_date <= today]
    buckets = {}
    for offset in range(1 - months, 1):
        start = month_start(today, offset)
        buckets[(start.year, start.month)] = {
            "label": f"{month_abbr[start.month]} {str(start.year)[-2:]}",
            "paid": 0.0, "expenses": 0.0, "sales": 0.0,
        }
    for s in sales:
        bucket = buckets[(s.sale_date.year, s.sale_date.month)]
        bucket["paid"] += s.amount_paid or 0
        bucket["sales"] += s.total
    for e in expenses:
        buckets[(e.expense_date.year, e.expense_date.month)]["expenses"] += e.amount or 0
    paid = sum(s.amount_paid or 0 for s in sales)
    costs = sum(e.amount or 0 for e in expenses)
    invoiced = sum(s.total for s in sales)
    balances = sum(s.balance for s in sales)
    chart = list(buckets.values())
    scale = max(1, *(max(abs(b["paid"]), abs(b["expenses"])) for b in chart))
    for b in chart:
        b["paid_width"] = abs(b["paid"]) / scale * 100
        b["expense_width"] = abs(b["expenses"]) / scale * 100
    categories = {}
    for e in expenses:
        key = e.category or "Other"
        categories[key] = categories.get(key, 0) + (e.amount or 0)
    return dict(first=first, last=today, months=months, sales=sales, expenses=expenses,
                paid=paid, costs=costs, invoiced=invoiced, net=paid-costs,
                outstanding=balances, chart=chart,
                categories=sorted(categories.items(), key=lambda x: x[1], reverse=True))


def csv_safe(value):
    """Prevent spreadsheet formula injection in user-entered strings."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value
