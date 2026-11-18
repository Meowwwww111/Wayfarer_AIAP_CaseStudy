"""Officer actions derived from validated status, never model-written payment instructions."""


def next_action(result):
    status = result["status"]
    if status == "replaced":
        return "Do not pay this submission. Review the linked corrected claim " + result["replaced_by"] + "."
    if status == "needs_information":
        missing = result.get("missing", [])
        return "Obtain or verify the missing evidence (" + ", ".join(missing) + "). Recheck before payment approval."
    if status == "needs_manual_review":
        return "Finance must resolve the document or duplicate conflict before approving an amount."
    if status == "processing_incomplete":
        return "Use the available findings for manual checking, or rerun after resolving the recorded processing failure."
    return "Check the cited evidence, listed amendments and amount differences. Inspect boarding-pass identity, dates and both journeys. Finance decides whether to approve."
