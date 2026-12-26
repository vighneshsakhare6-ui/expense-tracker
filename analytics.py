from collections import defaultdict
from datetime import date


def get_expense_summary(expenses):
    total_spent = sum(e.amount for e in expenses)

    today = date.today()
    this_month_total = sum(
        e.amount
        for e in expenses
        if e.date.year == today.year and e.date.month == today.month
    )

    # Category-wise totals
    category_totals = defaultdict(float)
    for e in expenses:
        category_totals[e.category] += e.amount

    # Monthly totals (sorted chronologically as "YYYY-MM" -> amount)
    monthly_raw = defaultdict(float)
    for e in expenses:
        key = e.date.strftime("%Y-%m")
        monthly_raw[key] += e.amount
    monthly_totals = dict(sorted(monthly_raw.items()))

    # Highest-spending category
    if category_totals:
        top_category = max(category_totals, key=category_totals.get)
        top_category_amount = category_totals[top_category]
    else:
        top_category = "None"
        top_category_amount = 0.0

    return {
        "total_spent": round(total_spent, 2),
        "this_month_total": round(this_month_total, 2),
        "top_category": top_category,
        "top_category_amount": round(top_category_amount, 2),
        "category_totals": dict(category_totals),
        "monthly_totals": monthly_totals,
    }