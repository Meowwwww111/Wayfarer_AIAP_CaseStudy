"""Small shared contracts for the authenticated local application."""
from dataclasses import dataclass
import re

from poc.wayfarer_workflow.identity import Principal
from poc.wayfarer_workflow.store import WorkflowError


@dataclass(frozen=True)
class AppUser:
    actor_id: str
    username: str
    display_name: str
    role: str

    @property
    def principal(self):
        actions = {'read', 'batch_create', 'approve', 'return', 'reject', 'export', 'validate'} if self.role == 'finance' else {'read'}
        return Principal(self.actor_id, self.display_name, frozenset(actions), is_human=True)

    def public(self):
        return {'actor_id': self.actor_id, 'username': self.username,
                'display_name': self.display_name, 'role': self.role,
                'identity_mode': 'local password account'}


def require_role(user, *roles):
    if not isinstance(user, AppUser):
        raise WorkflowError('AUTHENTICATION_REQUIRED')
    if user.role not in roles:
        raise WorkflowError('PERMISSION_DENIED')
    return user


def text(value, *, maximum=1000, empty=False):
    if (type(value) is not str or len(value) > maximum or (not empty and not value.strip())
            or any(ord(char) < 32 and char not in '\n\t' for char in value)):
        raise WorkflowError('INVALID_REQUEST')
    return value.strip()


def minimized_note(value, *, maximum=1200):
    value = text(value, maximum=maximum)
    value = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[email omitted]', value)
    value = re.sub(r'\b[A-Za-z]{1,2}\d{7,9}[A-Za-z]?\b', '[identifier omitted]', value)
    value = re.sub(r'(?<!\w)\+?\d[\d ()-]{7,}\d(?!\w)', '[number omitted]', value)
    return value
