"""Small, scoped tools. Model-selected actions have no payment or write access."""

import copy
import json
from pydantic import ValidationError

from manifest_reader import NeedsReview
from wayfarer_core.calculation import ClaimFacts, calculate_claim
from wayfarer_core.references import money
from .model import safe_payload


NO_ARGS = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


def strict_schema(value):
    if isinstance(value, dict):
        value = {key: strict_schema(item) for key, item in value.items() if key not in {"title", "default"}}
        if value.get("type") == "object":
            value["additionalProperties"] = False
            value["required"] = list(value.get("properties", {}))
    elif isinstance(value, list):
        value = [strict_schema(item) for item in value]
    return value


def calculation_schema():
    schema = ClaimFacts.model_json_schema()
    # Replacement links are established by Python, never asserted by a model.
    for name in ["replaced_by", "replacement_source"]:
        schema["properties"].pop(name)
    return strict_schema(schema)


def tool(name, description, schema=NO_ARGS):
    return {"type": "function", "function": {"name": name, "description": description,
                                               "parameters": copy.deepcopy(schema), "strict": True}}


TOOLS = [
    tool("list_claim_documents", "List the active claim's registered document IDs, roles and required-file presence."),
    tool("read_allowance_rules", "Read the complete Finance policy, case-free rules and rate cells."),
    tool("lookup_tour_and_leader", "Read authoritative days, region, assigned leader, HR status and normal rate for the active tour."),
    tool("find_related_claims", "Check other submissions for this tour and inspect explicit correction/sent-date evidence."),
    tool("read_evidence", "Read one registered document ID returned by list_claim_documents or find_related_claims. Manifest output contains flight-header fields only.",
         {"type": "object", "properties": {"document_id": {"type": "string"}},
          "required": ["document_id"], "additionalProperties": False}),
    tool("calculate_entitlement", "Submit candidate facts with source document/page references. Python verifies against evidence already read, applies authoritative rules and prepares the final Finance review. Missing facts must be null; amounts are SGD decimal strings. Never authorises payment.",
         calculation_schema()),
]
TOOL_NAMES = {tool["function"]["name"] for tool in TOOLS}
CALCULATE_TOOL = next(tool for tool in TOOLS if tool["function"]["name"] == "calculate_entitlement")


def canonical_facts(facts):
    """Normalise equivalent representations, without filling any missing fact."""
    value = facts.model_dump()
    if value["claimed_sgd"] is not None:
        value["claimed_sgd"] = format(money(value["claimed_sgd"]), ".2f")
    for change in value["ops_amendments"]:
        if change["field"] == "status":
            change["old_value"] = change["old_value"].strip().lower()
            change["new_value"] = change["new_value"].strip().lower()
        else:
            for key in ["old_value", "new_value"]:
                change[key] = format(money(change[key]), ".2f")
    return ClaimFacts.model_validate(value)


class ToolSession:
    def __init__(self, evidence, references, all_evidence, replacements, problems, failed_tours=(), unidentified=False):
        self.evidence = evidence
        self.references = references
        self.all_evidence = all_evidence
        self.replacements = replacements
        self.problems = problems
        self.failed_tours = set(failed_tours)
        self.unidentified = unidentified
        self.seen = set()
        self.read_ids = set()
        self.allowed = {"active:" + role: document for role, document in evidence.documents.items()}
        self.events = []
        self.failures = {}
        self.calculation_attempts = 0
        self.result = None
        self.terminal_reason = None

    def event(self, name, call_id, permission, outcome, reason=None):
        self.events.append({"step": len(self.events) + 1, "tool_call_id": call_id,
                            "tool": name if name in TOOL_NAMES else "unknown_tool",
                            "permission": "allowed" if permission else "denied", "outcome": outcome,
                            "reason": reason})

    def execute(self, name, arguments, call_id):
        if self.terminal_reason:
            self.event(name, call_id, False, "not_executed", "processing_stopped")
            return {"error": "processing_stopped", "retry_allowed": False}
        if name not in TOOL_NAMES:
            return self.reject(name, call_id, "unknown_tool", False)
        if not isinstance(arguments, dict):
            return self.reject(name, call_id, "arguments_must_be_object", False)
        safe_payload(arguments)
        try:
            if name == "calculate_entitlement":
                self.calculation_attempts += 1
                if self.calculation_attempts > 2:
                    self.terminal_reason = "calculation_retry_exhausted"
                    return self.reject(name, call_id, "calculation_retry_exhausted", True)
                result = self.calculate(arguments)
            elif name == "read_evidence":
                if set(arguments) != {"document_id"} or not isinstance(arguments["document_id"], str):
                    return self.reject(name, call_id, "invalid_read_arguments", False)
                identifier = arguments["document_id"]
                if identifier not in self.allowed:
                    return self.reject(name, call_id, "document_outside_active_or_related_scope", False)
                result = self.read(identifier)
            else:
                if arguments:
                    return self.reject(name, call_id, "unexpected_tool_arguments", False)
                result = getattr(self, name)()
            safe_payload(result)
            self.seen.add(name)
            self.event(name, call_id, True, "succeeded")
            if name == "read_evidence":
                # Registered IDs are safe to log; arbitrary model arguments are not.
                self.events[-1]["document_id"] = arguments["document_id"]
            return result
        except ValidationError:
            return self.reject(name, call_id, "candidate_schema_invalid", True)
        except NeedsReview as error:
            return self.reject(name, call_id, str(error), True)
        except (ValueError, KeyError):
            return self.reject(name, call_id, "candidate_or_reference_invalid", True)

    def reject(self, name, call_id, code, permission):
        key = (name, code)
        self.failures[key] = self.failures.get(key, 0) + 1
        retry = self.failures[key] == 1 and self.calculation_attempts < 2
        if not retry:
            self.terminal_reason = "targeted_retry_exhausted"
        self.event(name, call_id, permission, "rejected", code)
        # No raw candidate values or validation exception strings in feedback.
        return {"error": code, "retry_allowed": retry,
                "instruction": "Use the registered evidence and required tools; do not invent a fact to satisfy a rule."}

    def list_claim_documents(self):
        return {"claim_id": self.evidence.claim_id, "tour_code": self.evidence.tour_code,
                "documents": [{"document_id": identifier, **document.summary()} for identifier, document in self.allowed.items()
                              if identifier.startswith("active:")],
                "required_roles": ["claim", "manifest", "rooming_list", "boarding_pass"],
                "missing_roles": [role for role in ["claim", "manifest", "rooming_list", "boarding_pass"]
                                  if role not in self.evidence.documents]}

    def read_allowance_rules(self):
        root = self.references.root
        return {"policy": (root / "allowance_policy.md").read_text(encoding="utf-8"),
                "finance_rules": (root / "finance_rules.md").read_text(encoding="utf-8"),
                "rates": [{"region": region, "status": status, "daily_rate_sgd": format(rate["amount"], ".2f"),
                           "source": rate["source"]} for (region, status), rate in self.references.rates.items()],
                "reference_versions": self.references.versions}

    def lookup_tour_and_leader(self):
        return self.references.lookup_tour(self.evidence.tour_code)

    def find_related_claims(self):
        related = []
        for other in self.all_evidence.values():
            if other.tour_code == self.evidence.tour_code:
                document = other.documents["claim"]
                identifier = other.claim_id + ":claim"
                self.allowed[identifier] = document
                snippets = [{"text": row.text, "source": document.citation(row)} for row in document.rows
                            if "sent:" in row.text.lower() or "instead of" in row.text.lower() or "corrected" in row.text.lower()]
                related.append({"claim_id": other.claim_id, "claim_document_id": identifier,
                                "correction": other.correction, "correction_evidence": snippets})
        return {"tour_code": self.evidence.tour_code, "claims": related,
                "link_status": "needs_review" if self.evidence.claim_id in self.problems
                               or self.evidence.tour_code in self.failed_tours or self.unidentified else "checked"}

    def read(self, identifier):
        document = self.allowed[identifier]
        role = document.role
        output = {"document_id": identifier, "role": role, "source": document.citation()}
        if role == "manifest":
            output["permitted_flight_fields"] = document.flight
        elif role == "claim":
            output["pages"] = [{"page": page, "text": "\n".join(row.text for row in document.rows if row.page == page)}
                               for page in sorted({row.page for row in document.rows})]
        elif role == "rooming_list":
            guests = self.evidence.guests
            output["tour_code"] = self.evidence.tour_code
            output["printed_total"] = guests
            if guests:
                source = guests["source"]
                output["total_excerpt"] = next(row.text for row in document.rows
                                               if row.page == source["page"] and [round(v, 2) for v in row.bbox] == source["bbox"])
            else:
                output["error"] = "guest_total_requires_manual_check"
        elif role == "boarding_pass":
            output["presence_checked"] = True
            output["officer_check"] = "Inspect identity, dates and both journey legs; this reader checks presence only."
        self.read_ids.add(identifier)
        return output

    def calculate(self, arguments):
        # Defaults in ClaimFacts must not hide missing fields in a tool response.
        required = set(CALCULATE_TOOL["function"]["parameters"]["properties"])
        if set(arguments) != required:
            raise NeedsReview("candidate_fields_missing_or_extra")
        required_tools = {"list_claim_documents", "read_allowance_rules", "lookup_tour_and_leader", "find_related_claims"}
        if not required_tools.issubset(self.seen):
            raise NeedsReview("required_reference_checks_not_read")
        expected_reads = {"active:" + role for role in self.evidence.documents}
        if not expected_reads.issubset(self.read_ids):
            raise NeedsReview("required_available_evidence_not_read")
        facts = canonical_facts(ClaimFacts.model_validate(arguments))
        self.evidence.validate(facts)
        result = calculate_claim(facts, self.references)
        claim_id = self.evidence.claim_id
        if claim_id in self.problems or self.evidence.tour_code in self.failed_tours or self.unidentified:
            result.update(status="needs_manual_review", calculated_sgd=None,
                          reason=self.problems.get(claim_id, "batch_duplicate_check_needs_review"))
        elif claim_id in self.replacements:
            newer, source = self.replacements[claim_id]
            result["pre_replacement_calculation_sgd"] = result.get("calculated_sgd")
            original = result
            facts = facts.model_copy(update={"replaced_by": newer, "replacement_source": source})
            result = {**original, **calculate_claim(facts, self.references)}
        result["evidence"] = self.evidence.public_summary()
        result["payment_approved"] = False
        result["provenance_screen_pass"] = True
        result["complete_review_pass"] = None  # Requires independent officer/rubric assessment.
        self.result = result
        return {"checked": True, "status": result["status"], "calculated_sgd": result.get("calculated_sgd"),
                "payment_approved": False, "officer_inspection_required": True}

    def pending(self, status, reason):
        # Retain only findings actually read in this session. This is an incomplete
        # agent/workflow result, not a silent fallback to the successful rules run.
        expected = self.evidence.facts().model_dump()
        if "active:manifest" not in self.read_ids:
            expected.update(scheduled_departure=None, flight_source=None)
        if "active:rooming_list" not in self.read_ids:
            expected.update(guest_count=None, guest_source=None)
        if "active:claim" not in self.read_ids:
            expected.update(claimed_sgd=None, ops_amendments=[])
        result = calculate_claim(ClaimFacts.model_validate(expected), self.references)
        result["calculated_sgd"] = None
        result.update(status="processing_incomplete", reason=reason, payment_approved=False,
                      provenance_screen_pass=False, complete_review_pass=None)
        if "lookup_tour_and_leader" not in self.seen or "active:claim" not in self.read_ids:
            # A still-unread claim might contain an Ops override of the rate/total.
            for field in ["daily_rate_sgd", "daily_allowance_sgd", "recomputed_line_items_sgd", "difference_sgd"]:
                result[field] = None
        return result
