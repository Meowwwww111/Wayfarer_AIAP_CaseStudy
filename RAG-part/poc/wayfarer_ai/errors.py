"""Safe finite diagnostics: never retain or render provider/document exception text."""
MESSAGES = {
    "INVALID_SCHEMA": "Input or candidate does not satisfy the shared schema.",
    "INVALID_PROVENANCE": "Evidence coordinates or content digest cannot be verified.",
    "UNAUTHORIZED_SCOPE": "The requested evidence is outside the permitted claim scope.",
    "PRIVACY_BLOCKED": "The permitted synthetic input boundary was not satisfied.",
    "POLICY_BLOCKED": "Applicable approved policy evidence is unavailable.",
    "BUDGET_EXHAUSTED": "An enforced operation limit was reached.",
    "TRANSIENT_PROVIDER_FAILURE": "The bounded extraction attempt failed transiently.",
    "PROVIDER_FAILURE": "The extraction adapter failed safely.",
    "PROVIDER_DISABLED": "Actual-provider integration is disabled pending approval.",
    "STALE_VERSION": "The evidence or claim version is no longer current.",
    "TIMEOUT": "The bounded extraction deadline was exceeded.",
    "UNSUPPORTED_VERSION": "The requested schema or configuration version is unsupported.",
}


class BoundaryError(Exception):
    def __init__(self, code: str):
        self.code = code if code in MESSAGES else "INVALID_SCHEMA"
        self.message = MESSAGES[self.code]
        super().__init__(self.message)

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "retryable": self.code == "TRANSIENT_PROVIDER_FAILURE"}
