"""Provider-independent wallet records stored in Amazon S3."""

import json
import re
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from botocore.exceptions import ClientError
from .errors import RecordingError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

__version__ = "1.0.0"


_KIND_PATTERN = r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)*$"
_EMPLOYEE_PATTERN = r"[a-z]{2}[0-9]{5}"
_STUDIO_METADATA = Path("/opt/ml/metadata/resource-metadata.json")


class WalletRecord(BaseModel):
    """Common envelope. The module owns the payload schema."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    envelope_version: int = Field(default=1, ge=1)
    record_id: UUID
    kind: str = Field(pattern=_KIND_PATTERN, max_length=100)
    payload_version: int = Field(ge=1)
    recorded_at: AwareDatetime
    source_ref: str | None = None
    payload: JsonValue


class IdentityError(ValueError):
    """The storage principal or execution scope cannot be resolved consistently."""


def _ada_identity(session):
    """Resolve storage identity, preserving the historical ADA employee scope.

    Other principals are stable namespaces, not assertions of employee identity.
    Model credentials are deliberately not involved in this resolution.
    """
    identity = session.client("sts").get_caller_identity()
    arn = re.fullmatch(r"arn:[a-z0-9-]+:sts::([0-9]{12}):assumed-role/[^/]+/([^/]+)", identity.get("Arn", ""))
    account = identity.get("Account", "")
    principal = identity.get("Arn", "")
    if not re.fullmatch(r"[0-9]{12}", account) or not principal.startswith("arn:"):
        raise IdentityError("Expected a consistent AWS storage identity.")
    if arn and (arn[1] != account or identity.get("UserId", "").partition(":")[2] != arn[2]):
        raise IdentityError("Expected a consistent STS assumed-role identity.")
    if not _STUDIO_METADATA.exists():
        # Role identity, unlike its session name, remains stable across refreshes.
        stable = identity.get("UserId", "").split(":", 1)[0] if arn else principal
        if not stable:
            raise IdentityError("AWS storage principal is missing.")
        person = "aws-" + hashlib.sha256(f"{account}:{stable}".encode()).hexdigest()[:32]
        return person, "aws_principal", "aws-" + account, "local"
    try:
        metadata = json.loads(_STUDIO_METADATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise IdentityError("ADA Studio metadata is required for automatic person/space scope.") from error
    if not isinstance(metadata, dict):
        raise IdentityError("Invalid Studio metadata.")
    resource = re.fullmatch(r"arn:[a-z0-9-]+:sagemaker:([^:]+):([0-9]{12}):app/([^/]+)/([^/]+)/([^/]+)/([^/]+)", metadata.get("ResourceArn", ""))
    if not resource or resource[2] != account:
        raise IdentityError("Expected a Studio application ARN in the current AWS account.")
    domain = metadata.get("DomainId") or resource[3]
    if domain != resource[3]:
        raise IdentityError("Studio domain metadata conflicts with its ARN.")
    space = metadata.get("SpaceName")
    if not space and resource[5] in {"JupyterLab", "CodeEditor"}:
        space = resource[4]
    if not isinstance(space, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}", space) or space != resource[4]:
        raise IdentityError("A Studio Space could not be identified automatically; no records were written.")
    employee = arn[2] if arn and re.fullmatch(_EMPLOYEE_PATTERN, arn[2]) else None
    source = "sts_role_session"
    if employee is None:
        details = session.client("sagemaker", region_name=resource[1]).describe_space(DomainId=domain, SpaceName=space)
        if details.get("SpaceSharingSettings", {}).get("SharingType") == "Private":
            employee = details.get("OwnershipSettings", {}).get("OwnerUserProfileName")
            if not isinstance(employee, str) or not employee.strip():
                raise IdentityError("Private Studio Space has no owner profile.")
            source = "private_space_owner"
            if not re.fullmatch(_EMPLOYEE_PATTERN, employee):
                employee = "studio-" + hashlib.sha256(f"{account}:{domain}:{employee}".encode()).hexdigest()[:32]
        else:
            # Shared roles must not be presented as an identified human. Scope
            # by the actual AWS role and label it explicitly as a principal.
            stable = identity.get("UserId", "").split(":", 1)[0] if arn else principal
            employee = "aws-" + hashlib.sha256(f"{account}:{stable}".encode()).hexdigest()[:32]
            source = "shared_space_principal"
    return employee, source, domain, space


def _s3_location(uri: str) -> tuple[str, str]:
    location = urlsplit(uri)
    raw_key = location.path.removeprefix("/")
    prefix = raw_key.rstrip("/")
    if (
        location.scheme != "s3"
        or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", location.netloc)
        or any(char.isspace() or char in "?#" for char in uri)
        or (prefix and any(part in {"", ".", ".."} for part in prefix.split("/")))
    ):
        raise ValueError("Expected a plain S3 bucket URI and optional prefix.")
    return location.netloc, raw_key


class S3Store:
    def __init__(self, base_uri: str, *, session=None):
        self._base_uri = base_uri
        bucket, prefix = _s3_location(base_uri)
        if session is None:
            import boto3

            session = boto3.Session()
        self._session = session
        self._employee, self._identity_source, self._domain_id, self._space_id = _ada_identity(session)
        self._bucket = bucket
        self._prefix = "/".join(part for part in (prefix.rstrip("/"), self._employee) if part) + "/"
        self._prefix += f"domains/{self._domain_id}/spaces/{self._space_id}/"
        from botocore.config import Config
        self._s3 = session.client("s3", config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 2}))

    def resolve_identity(self):
        return _ada_identity(self._session)

    @property
    def employee_id(self) -> str:
        return self._employee

    @property
    def identity_source(self) -> str:
        return self._identity_source

    def storage_usage(self) -> tuple[int, int]:
        """Return the number and total size of visible objects in this prefix."""
        pages = self._s3.get_paginator("list_objects_v2").paginate(
            Bucket=self._bucket, Prefix=self._prefix,
        )
        count = size = 0
        for page in pages:
            for obj in page.get("Contents", []):
                count += 1
                size += obj["Size"]
        return count, size

    @property
    def user_uri(self) -> str:
        return f"s3://{self._bucket}/{self._prefix}"

    def record(
        self,
        kind: str,
        payload: BaseModel | JsonValue,
        *,
        payload_version: int = 1,
        source_ref: str | None = None,
        record_id: UUID | None = None,
    ) -> str:
        """Append one record and return its exact S3 URI."""
        if isinstance(payload, BaseModel):
            payload = payload.model_dump(mode="json")
        record = WalletRecord(
            record_id=record_id if record_id is not None else uuid4(), kind=kind, payload_version=payload_version,
            recorded_at=datetime.now(timezone.utc), source_ref=source_ref, payload=payload,
        )
        partition = "by-id" if record_id is not None else str(record.recorded_at.date())
        key = f"{self._prefix}records/{kind}/{partition}/{record.record_id}.json"
        body = json.dumps(record.model_dump(mode="json"), ensure_ascii=False, allow_nan=False)
        uri = f"s3://{self._bucket}/{key}"
        try:
            self._s3.put_object(
                Bucket=self._bucket, Key=key, Body=body.encode("utf-8"),
                ContentType="application/json", IfNoneMatch="*",
            )
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if record_id is None or code not in {"PreconditionFailed", "412", "ConditionalRequestConflict"}:
                raise
            try:
                existing = self.read(uri)
            except Exception:
                raise error
            def logical(value):
                return json.dumps(value.model_dump(mode="json", exclude={"recorded_at"}), sort_keys=True)
            if logical(existing) != logical(record):
                raise error
        from ._execution_index import index_result
        index_result(self, uri, kind, record.payload)
        return uri

    def read_json(self, uri: str) -> JsonValue:
        """Read JSON in this employee's S3 prefix, including historical objects."""
        bucket, key = _s3_location(uri)
        if bucket != self._bucket or not key.startswith(self._prefix) or key == self._prefix:
            raise ValueError("The URI must point to an object under the employee's wallet prefix.")
        response = self._s3.get_object(Bucket=bucket, Key=key)
        with response["Body"] as body:
            return json.load(body)

    def read(self, uri: str) -> WalletRecord:
        record = WalletRecord.model_validate(self.read_json(uri))
        if record.envelope_version != 1:
            raise ValueError(f"Unsupported record envelope version: {record.envelope_version}")
        return record

    def list_records(self, kind: str | None = None):
        """Yield record URIs, optionally limited to a module kind."""
        if kind is not None and (len(kind) > 100 or not re.fullmatch(_KIND_PATTERN, kind)):
            raise ValueError("Invalid record kind.")
        prefix = f"{self._prefix}records/"
        if kind is not None:
            prefix += kind + "/"
        pages = self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
        for page in pages:
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if key.endswith(".json"):
                    yield f"s3://{self._bucket}/{key}"


    @property
    def space_id(self):
        return self._space_id

    def record_result(self, result, *, system_name: str, source_ref=None):
        """Persist the SDK public evidence export without depending on the SDK."""
        evidence = result.evidence()
        return self.record("agentic.result", {
            "system_name": system_name, "employee_id": self.employee_id,
            "space_id": self.space_id, "evidence": evidence,
        }, source_ref=source_ref)

