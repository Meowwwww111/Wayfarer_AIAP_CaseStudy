"""Apply Finance rules to candidate facts supplied by the caller.

This calculator validates structure and rule inputs. The application must first
verify document identity, source role and factual support. This module does not
read PDF evidence or grant payment approval.
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .references import money


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    document: str = Field(min_length=1, max_length=200)
    page: int = Field(ge=1)


class OpsAmendment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    field: Literal["status", "daily_rate", "total"]
    old_value: str = Field(min_length=1, max_length=30)
    new_value: str = Field(min_length=1, max_length=30)
    source: EvidenceReference

    @model_validator(mode="after")
    def check_value(self):
        if self.field == "status":
            if self.new_value.strip().lower() not in {"staff", "freelancer"}:
                raise ValueError("invalid_amended_status")
        else:
            money(self.new_value)
        return self


class ClaimFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    claim_id: str = Field(pattern=r"^C-\d{4}$")
    tour_code: str = Field(pattern=r"^(AS|AU|EU)-[A-Z]{3}-\d{4}-[A-Z]$")
    claimed_sgd: str | None = None
    scheduled_departure: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    flight_source: EvidenceReference | None = None
    guest_count: int | None = Field(default=None, ge=0, le=10000)
    guest_source: EvidenceReference | None = None
    supporting_documents_complete: bool
    ops_amendments: list[OpsAmendment] = Field(default_factory=list)
    replaced_by: str | None = Field(default=None, pattern=r"^C-\d{4}$")
    replacement_source: EvidenceReference | None = None

    @field_validator("claimed_sgd")
    @classmethod
    def check_claimed_amount(cls, value):
        if value is not None:
            money(value)
        return value

    @model_validator(mode="after")
    def check_conflicts(self):
        fields = [change.field for change in self.ops_amendments]
        if len(fields) != len(set(fields)):
            raise ValueError("multiple_amendments_to_same_field_need_review")
        if self.replaced_by == self.claim_id:
            raise ValueError("claim_cannot_replace_itself")
        return self


def as_sgd(value):
    return format(value, ".2f") if value is not None else None


def calculate_claim(facts: ClaimFacts, references):
    """Return a calculated or pending review for an already validated fact object."""
    amendments = {change.field: change for change in facts.ops_amendments}
    flags = [{"code": "ops_amendment", **change.model_dump()}
             for change in facts.ops_amendments]
    if facts.replaced_by is not None:
        if facts.replacement_source is None:
            return {"claim_id": facts.claim_id, "status": "needs_manual_review",
                    "calculated_sgd": None, "reason": "replacement_evidence_needed", "flags": flags}
        original = calculate_claim(facts.model_copy(update={"replaced_by": None, "replacement_source": None}), references)
        source = facts.replacement_source.model_dump()
        # A replaced submission has no current entitlement comparison. Preserve
        # its earlier calculation as history, not as a refund or payment delta.
        return {**original, "status": "replaced", "calculated_sgd": "0.00",
                "difference_sgd": None, "recomputed_line_items_sgd": None,
                "daily_rate_sgd": None, "daily_allowance_sgd": None,
                "post_midnight_sgd": None, "large_group_sgd": None, "missing": [],
                "replaced_by": facts.replaced_by, "source": source,
                "pre_replacement_calculation_sgd": original.get("calculated_sgd"),
                "pre_replacement_difference_sgd": original.get("difference_sgd"),
                "pre_replacement": original,
                "difference_basis": "not_applicable_to_replaced_submission",
                "flags": [*flags, {"code": "claim_replaced", "replaced_by": facts.replaced_by, "source": source}]}

    tour = references.lookup_tour(facts.tour_code)
    status = amendments["status"].new_value.strip().lower() if "status" in amendments else tour["hr_status"]
    rate_entry = references.rate_for(tour["region"], status)
    daily_rate = money(amendments["daily_rate"].new_value) if "daily_rate" in amendments else rate_entry["amount"]
    daily_amount = tour["days"] * daily_rate
    missing = []
    if not facts.supporting_documents_complete:
        missing.append("required_supporting_document")
    midnight = None
    if facts.scheduled_departure is not None and facts.flight_source is not None:
        midnight = references.midnight_extra if "00:00" <= facts.scheduled_departure <= "05:59" else Decimal("0")
    else:
        missing.append("scheduled_outbound_departure_and_manifest_source")
    group = None
    if facts.guest_count is not None and facts.guest_source is not None:
        group = references.group_extra if facts.guest_count >= 31 else Decimal("0")
    else:
        missing.append("first_hotel_guest_total_and_rooming_list_source")

    recomputed = daily_amount + midnight + group if not missing else None
    amount = recomputed
    if recomputed is not None and "total" in amendments:
        amount = money(amendments["total"].new_value)
    claimed = money(facts.claimed_sgd) if facts.claimed_sgd is not None else None
    difference = amount - claimed if amount is not None and claimed is not None else None
    if difference is not None and difference != 0:
        flags.append({"code": "amount_difference", "difference_sgd": as_sgd(difference)})
    return {
        "claim_id": facts.claim_id, "tour_code": facts.tour_code,
        "status": "needs_information" if missing else "ready_for_review",
        "claimed_sgd": as_sgd(claimed), "calculated_sgd": as_sgd(amount),
        "recomputed_line_items_sgd": as_sgd(recomputed), "difference_sgd": as_sgd(difference),
        "days": tour["days"], "region": tour["region"], "tour_leader_id": tour["tour_leader_id"],
        "hr_status": tour["hr_status"], "applied_status": status,
        "daily_rate_sgd": as_sgd(daily_rate), "daily_allowance_sgd": as_sgd(daily_amount),
        "post_midnight_sgd": as_sgd(midnight), "large_group_sgd": as_sgd(group),
        "scheduled_departure": facts.scheduled_departure, "guest_count": facts.guest_count,
        "sources": {**tour["sources"],
                    "applied_rate": amendments["daily_rate"].source.model_dump() if "daily_rate" in amendments else rate_entry["source"],
                    "flight": facts.flight_source.model_dump() if facts.flight_source else None,
                    "guests": facts.guest_source.model_dump() if facts.guest_source else None},
        "missing": missing, "flags": flags, "reference_versions": references.versions,
        "rule_sources": ["allowance_policy.md sections 2, 4, 5 and 8; footnote 1",
                         "finance_rules.md; original data_guide.docx sections 3.1–3.3"],
    }
