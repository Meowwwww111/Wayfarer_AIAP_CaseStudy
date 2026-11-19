"""Transaction-owned operation reservations with immutable replay bindings."""
import hashlib
import json
import re

from .store import WorkflowError, canonical


_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,255}\Z')
_STATUSES = frozenset({'InProgress', 'OutcomeUnknown', 'Complete', 'Failed'})


def _identifier(value):
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _encoded(value):
    try:
        encoded = canonical(value)
        if len(encoded.encode()) > 4_000_000:
            raise ValueError()
        return encoded
    except (TypeError, ValueError, RecursionError):
        raise WorkflowError('INVALID_OPERATION') from None


def initialize_operations(db):
    db.execute('''CREATE TABLE IF NOT EXISTS h_operations (
        operation_key TEXT PRIMARY KEY, kind TEXT NOT NULL, actor_id TEXT NOT NULL,
        scope TEXT NOT NULL, request_fingerprint TEXT NOT NULL, status TEXT NOT NULL,
        result TEXT)''')


def get_operation(db, key):
    if not _identifier(key):
        raise WorkflowError('INVALID_OPERATION')
    row = db.execute('''SELECT operation_key,kind,actor_id,scope,request_fingerprint,status,result
                        FROM h_operations WHERE operation_key=?''', (key,)).fetchone()
    if row is None:
        raise WorkflowError('OPERATION_NOT_FOUND')
    names = ('key', 'kind', 'actor_id', 'scope', 'request_fingerprint', 'status', 'result')
    result = dict(zip(names, row))
    result['scope'] = json.loads(result['scope'])
    result['result'] = json.loads(result['result']) if result['result'] is not None else None
    return result


def reserve_operation(db, key, kind, actor_id, scope, request):
    """Reserve once within the caller's transaction; never commit it here."""
    if not all(_identifier(value) for value in (key, kind, actor_id)):
        raise WorkflowError('INVALID_OPERATION')
    if not isinstance(scope, (str, list, dict)):
        raise WorkflowError('INVALID_OPERATION')
    encoded_scope = _encoded(scope)
    request_fingerprint = hashlib.sha256(_encoded(request).encode()).hexdigest()
    cursor = db.execute('''INSERT INTO h_operations
        (operation_key,kind,actor_id,scope,request_fingerprint,status,result)
        VALUES(?,?,?,?,?,'InProgress',NULL) ON CONFLICT(operation_key) DO NOTHING''',
        (key, kind, actor_id, encoded_scope, request_fingerprint))
    current = get_operation(db, key)
    if (current['kind'] != kind or current['actor_id'] != actor_id
            or _encoded(current['scope']) != encoded_scope
            or current['request_fingerprint'] != request_fingerprint):
        raise WorkflowError('OPERATION_CONFLICT')
    return {**current, 'new': cursor.rowcount == 1}


def finish_operation(db, key, result, status='Complete'):
    if not isinstance(status, str) or status not in _STATUSES:
        raise WorkflowError('INVALID_OPERATION_STATUS')
    encoded = _encoded(result)
    current = get_operation(db, key)
    if current['status'] in {'Complete', 'Failed'}:
        if current['status'] != status or _encoded(current['result']) != encoded:
            raise WorkflowError('OPERATION_CONFLICT')
        return current
    db.execute('UPDATE h_operations SET status=?,result=? WHERE operation_key=?', (status, encoded, key))
    return get_operation(db, key)
