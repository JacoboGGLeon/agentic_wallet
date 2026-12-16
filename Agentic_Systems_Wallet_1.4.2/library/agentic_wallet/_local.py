"""Atomic filesystem records using the same envelope and reservation semantics."""
import getpass
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import portalocker
from urllib.parse import urlsplit
from urllib.request import url2pathname
from uuid import uuid4

from botocore.exceptions import ClientError

from ._storage import S3Store, WalletRecord, _KIND_PATTERN
import re


def local_identity():
    principal = f"{getpass.getuser()}@{socket.gethostname()}"
    return ("local-" + hashlib.sha256(principal.encode()).hexdigest()[:32],
            "local_os_user", "local", "default")


class LocalStore(S3Store):
    """Local OS identity is a namespace; filesystem permissions govern access."""
    def __init__(self, path):
        self._root = Path(path).expanduser().resolve()
        self._base_uri = self._root.as_uri()
        self._session = None
        self._employee, self._identity_source, self._domain_id, self._space_id = local_identity()
        self._directory = self._root / self._employee / 'domains' / self._domain_id / 'spaces' / self._space_id

    def resolve_identity(self):
        return local_identity()

    @property
    def user_uri(self):
        return self._directory.as_uri() + '/'

    def _check_write_path(self, parent):
        # All path components are generated from validated kind/UUID/date.
        # Check existing ancestors directly: Windows resolve() of concurrently
        # created ancestors can temporarily return a different canonical alias.
        parent.relative_to(self._root)
        current = parent
        while current != self._root:
            try:
                info = current.lstat()
            except FileNotFoundError:
                pass
            else:
                if stat.S_ISLNK(info.st_mode) or (getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)):
                    raise ValueError('Local wallet directories must not contain symlinks or junctions.')
            current = current.parent

    def record(self, kind, payload, *, payload_version=1, source_ref=None, record_id=None):
        from datetime import datetime, timezone
        if hasattr(payload, 'model_dump'):
            payload = payload.model_dump(mode='json')
        record = WalletRecord(record_id=record_id or uuid4(), kind=kind,
                              payload_version=payload_version, recorded_at=datetime.now(timezone.utc),
                              source_ref=source_ref, payload=payload)
        partition = 'by-id' if record_id is not None else str(record.recorded_at.date())
        target = self._directory / 'records' / kind / partition / f'{record.record_id}.json'
        self._check_write_path(target.parent)
        target.parent.mkdir(parents=True, exist_ok=True)
        self._check_write_path(target.parent)
        temporary = target.with_name('.' + str(uuid4()) + '.tmp')
        try:
            with temporary.open('xb') as output:
                output.write(record.model_dump_json().encode())
                output.flush()
                os.fsync(output.fileno())
            # OS locks work on Windows and POSIX without requiring hard-link
            # privileges. Publish only complete bytes, and never overwrite a slot.
            with portalocker.Lock(self._directory / '.lock', mode='a+b', timeout=30):
                if target.exists():
                    existing = WalletRecord.model_validate_json(target.read_bytes())
                    exclude = {'recorded_at'}
                    if record_id is None or existing.model_dump(exclude=exclude) != record.model_dump(exclude=exclude):
                        raise ClientError({'Error': {'Code': 'PreconditionFailed'}}, 'PutObject')
                else:
                    os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        uri = target.as_uri()
        from ._execution_index import index_result
        index_result(self, uri, kind, record.payload)
        return uri

    def read_json(self, uri):
        parsed = urlsplit(uri)
        if parsed.scheme != 'file' or parsed.netloc not in {'', 'localhost'} or parsed.query or parsed.fragment:
            raise ValueError('Expected a local file URI in this wallet scope.')
        path = Path(url2pathname(parsed.path)).resolve()
        if not path.is_relative_to(self._directory.resolve()) or path == self._directory:
            raise ValueError('The URI must be under this wallet scope.')
        with portalocker.Lock(self._directory / '.lock', mode='rb', timeout=30):
            return json.loads(path.read_text(encoding='utf-8'))

    def list_records(self, kind=None):
        if kind is not None and (len(kind) > 100 or not re.fullmatch(_KIND_PATTERN, kind)):
            raise ValueError('Invalid record kind.')
        directory = self._directory / 'records'
        if kind is not None:
            directory /= kind
        for path in sorted(directory.rglob('*.json')):
            if path.resolve().is_relative_to(self._directory.resolve()):
                yield path.as_uri()

    def storage_usage(self):
        files = [p for p in self._directory.rglob('*.json') if p.resolve().is_relative_to(self._directory.resolve())]
        return len(files), sum(p.stat().st_size for p in files)
