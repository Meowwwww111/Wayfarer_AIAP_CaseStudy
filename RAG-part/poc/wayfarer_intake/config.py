"""Bounded local settings; values never appear in logs or status responses."""
import os
from pathlib import Path
import re

KEYS = frozenset({'GMAIL_CLIENT_ID', 'GMAIL_CLIENT_SECRET', 'GMAIL_REFRESH_TOKEN',
    'GMAIL_SCOPES', 'GMAIL_INTAKE_QUERY', 'GMAIL_ACCOUNT_EMAIL', 'DRIVE_CLIENT_ID',
    'DRIVE_CLIENT_SECRET', 'DRIVE_REFRESH_TOKEN', 'DRIVE_SCOPES', 'DRIVE_FOLDER_ID',
    'DRIVE_ACCOUNT_EMAIL'})

DEMO_IDS = ('C-0902', 'C-0903', 'C-0904', 'C-0910', 'C-0913',
            'C-0914', 'C-0915', 'C-0923', 'C-0925', 'C-0926')


def load_env(path=Path('.env')):
    path = Path(path)
    if path.is_symlink() or path.stat().st_size > 1_048_576:
        raise ValueError('INVALID_INTAKE_SETTINGS')
    values = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:].lstrip()
        key, sep, value = line.partition('=')
        key = key.strip()
        if not sep or key not in KEYS:
            continue
        if key in values:
            raise ValueError('DUPLICATE_INTAKE_SETTING')
        value = value.strip()
        if value.startswith(('"', "'")):
            match = re.fullmatch(r"(['\"])(.*?)\1\s*(?:#.*)?", value)
            if not match:
                raise ValueError('INVALID_INTAKE_SETTINGS')
            value = match[2]
        else:
            value = re.split(r'\s+#', value, maxsplit=1)[0].rstrip()
        values[key] = value
    values.update({key: os.environ[key] for key in KEYS if key in os.environ})
    return values
