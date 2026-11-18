"""Read the supplied reference files without consulting the scoring key."""

import csv
import hashlib
import re
from decimal import Decimal, DecimalException
from pathlib import Path

from openpyxl import load_workbook


def money(value):
    """Require finite, non-negative SGD amounts with at most two decimal places."""
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0:
            raise ValueError("invalid_money")
        cents = Decimal("0.01")
        normalised = amount.quantize(cents)
        if amount != normalised:
            raise ValueError("unsupported_money_precision")
        return normalised
    except DecimalException:
        raise ValueError("invalid_money") from None


def csv_index(path, key):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if key not in (reader.fieldnames or []):
            raise ValueError("missing_reference_column")
        rows = {}
        for line, row in enumerate(reader, start=2):
            identifier = row.get(key)
            if not identifier or identifier in rows:
                raise ValueError("missing_or_duplicate_reference_id")
            rows[identifier] = {**row, "source": {"document": path.name, "row": line}}
    return rows


class ReferenceStore:
    def __init__(self, data_root):
        self.root = Path(data_root)
        self.tours = csv_index(self.root / "tour_assignments.csv", "tour_code")
        self.leaders = csv_index(self.root / "hr_tour_leaders.csv", "tour_leader_id")
        rate_path = self.root / "master_rate_sheet.xlsx"
        self.versions = {
            name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
            for name in ["tour_assignments.csv", "hr_tour_leaders.csv", "master_rate_sheet.xlsx",
                         "allowance_policy.md", "finance_rules.md"]
        }
        self.rates = {}
        workbook = load_workbook(rate_path, read_only=True, data_only=True)
        try:
            sheet = workbook["Rates"]
            if [sheet[c].value for c in ["A5", "B5", "C5"]] != ["Region", "Staff", "Freelancer"]:
                raise ValueError("unrecognised_rate_sheet")
            for row in range(6, 9):
                region = sheet[f"A{row}"].value
                if region not in {"Asia", "Australia", "Europe"}:
                    raise ValueError("unrecognised_rate_region")
                for column, status in [("B", "staff"), ("C", "freelancer")]:
                    cell = f"{column}{row}"
                    self.rates[(region, status)] = {
                        "amount": money(sheet[cell].value),
                        "source": {"document": rate_path.name, "sheet": "Rates", "cell": cell},
                    }
            if sheet["A12"].value != "Post-midnight departure" or sheet["A13"].value != "Large group":
                raise ValueError("unrecognised_extra_allowances")
            self.midnight_extra = money(sheet["C12"].value)
            self.group_extra = money(sheet["C13"].value)
        finally:
            workbook.close()

    def lookup_tour(self, tour_code):
        tour = self.tours.get(tour_code)
        if tour is None:
            raise ValueError("tour_not_in_reference")
        leader = self.leaders.get(tour["tour_leader_id"])
        if leader is None:
            raise ValueError("leader_not_in_hr_reference")
        status = leader["status"].strip().lower()
        if status not in {"staff", "freelancer"}:
            raise ValueError("unrecognised_hr_status")
        region = {"AS": "Asia", "AU": "Australia", "EU": "Europe"}.get(tour_code[:2])
        days = re.findall(r"\b(\d{1,2})D(?:\d+N)?\b", tour["tour_name"], re.IGNORECASE)
        if region is None or len(days) != 1 or int(days[0]) < 1:
            raise ValueError("unrecognised_tour_region_or_days")
        rate = self.rate_for(region, status)
        return {
            "tour_code": tour_code, "tour_name": tour["tour_name"],
            "days": int(days[0]), "region": region,
            "tour_leader_id": tour["tour_leader_id"], "hr_status": status,
            "daily_rate": format(rate["amount"], ".2f"),
            "sources": {"tour": tour["source"], "hr": leader["source"], "rate": rate["source"]},
        }

    def rate_for(self, region, status):
        try:
            return self.rates[(region, status)]
        except KeyError:
            raise ValueError("rate_not_in_reference") from None
