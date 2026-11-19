"""Fixed local demonstration identities; no production authentication is claimed."""
from dataclasses import dataclass
import secrets
from threading import RLock

from .store import WorkflowError


IDENTITY_MODE = 'local demo identity; no production authentication'
_ACTIONS = frozenset({'read', 'intake', 'correct', 'validate', 'batch_create', 'approve',
                      'return', 'reject', 'export', 'reconcile', 'admin_context'})
_HUMAN_ACTIONS = frozenset({'approve', 'return', 'reject', 'reconcile'})


@dataclass(frozen=True)
class Principal:
    actor_id: str
    display_name: str
    roles: frozenset[str]
    run_ids: frozenset[str] | None = None
    claim_ids: frozenset[str] | None = None
    is_human: bool = True

    def __post_init__(self):
        try:
            if (not isinstance(self.actor_id, str) or not self.actor_id.strip()
                    or not isinstance(self.display_name, str) or not self.display_name.strip()
                    or isinstance(self.roles, str) or not isinstance(self.is_human, bool)):
                raise ValueError()
            for field in ('roles', 'run_ids', 'claim_ids'):
                value = getattr(self, field)
                if value is None and field != 'roles':
                    continue
                if isinstance(value, str):
                    raise ValueError()
                value = frozenset(value)
                if any(not isinstance(item, str) or not item for item in value):
                    raise ValueError()
                object.__setattr__(self, field, value)
        except (TypeError, ValueError):
            raise WorkflowError('INVALID_PRINCIPAL') from None


def authorize(principal, action, run_id=None, claim_ids=()):
    """Enforce server-owned permissions and explicit run/claim scope."""
    if not isinstance(principal, Principal):
        raise WorkflowError('AUTHENTICATION_REQUIRED')
    if not isinstance(action, str) or action not in _ACTIONS or action not in principal.roles:
        raise WorkflowError('PERMISSION_DENIED')
    if action in _HUMAN_ACTIONS and not principal.is_human:
        raise WorkflowError('HUMAN_ACTION_REQUIRED')
    if run_id is not None and (not isinstance(run_id, str)
                               or principal.run_ids is not None and run_id not in principal.run_ids):
        raise WorkflowError('SCOPE_DENIED')
    if isinstance(claim_ids, str):
        raise WorkflowError('SCOPE_DENIED')
    try:
        requested = tuple(claim_ids)
        if any(not isinstance(item, str) or not item for item in requested):
            raise ValueError()
        if principal.claim_ids is not None and any(item not in principal.claim_ids for item in requested):
            raise ValueError()
    except (TypeError, ValueError):
        raise WorkflowError('SCOPE_DENIED') from None
    return principal


_PROFILES = {
    'finance': Principal('demo-finance', 'Demo Finance officer', _ACTIONS),
    'reviewer': Principal('demo-reviewer', 'Demo Finance reviewer',
                          {'read', 'correct', 'validate', 'batch_create', 'return'}),
    'auditor': Principal('demo-auditor', 'Demo read-only auditor', {'read'}),
    'processor': Principal('demo-processor', 'Demo document processor', {'read', 'intake'}, is_human=False),
}


class DemoSessions:
    """Opaque revocable sessions selecting only fixed demonstration profiles."""
    def __init__(self):
        self._sessions = {}
        self._lock = RLock()

    def profiles(self):
        return [{'profile_id': key, 'display_name': principal.display_name,
                 'roles': sorted(principal.roles), 'identity_mode': IDENTITY_MODE}
                for key, principal in _PROFILES.items()]

    def create(self, profile_id):
        if not isinstance(profile_id, str) or profile_id not in _PROFILES:
            raise WorkflowError('INVALID_PROFILE')
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[token] = _PROFILES[profile_id]
        return token

    def resolve(self, token):
        if not isinstance(token, str) or not token:
            raise WorkflowError('AUTHENTICATION_REQUIRED')
        with self._lock:
            principal = self._sessions.get(token)
        if principal is None:
            raise WorkflowError('AUTHENTICATION_REQUIRED')
        return principal

    def revoke(self, token):
        if isinstance(token, str):
            with self._lock:
                self._sessions.pop(token, None)
