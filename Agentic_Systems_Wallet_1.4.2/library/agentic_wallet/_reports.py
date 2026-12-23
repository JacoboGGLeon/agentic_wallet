"""Snapshot query objects. Rendering/exporting never reads S3 or invokes a model."""
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass, asdict
from datetime import datetime
from zoneinfo import ZoneInfo
import json


def walk(evidence):
    yield evidence
    for child in evidence.get("children") or []:
        yield from walk(child)


def tool_events(evidence):
    unique = {}
    for node in walk(evidence):
        for index, event in enumerate(node.get("tool_events") or []):
            key = event.get("id") or (node.get("execution_id"), index)
            unique[key] = event
    return list(unique.values())


def metrics(evidence):
    usage = evidence.get("usage") or {}
    incoming = usage.get("input_tokens", usage.get("prompt_tokens"))
    outgoing = usage.get("output_tokens", usage.get("completion_tokens"))
    total = usage.get("total_tokens")
    if total is None and incoming is not None and outgoing is not None:
        total = incoming + outgoing
    return {"input_tokens": incoming, "output_tokens": outgoing, "total_tokens": total,
            "model_requests": usage.get("inference_requests"), "sdk_requests": usage.get("requests")}


def evidence_output(evidence):
    """Preserve valid JSON values, including false, zero and empty containers."""
    value = evidence.get("data")
    return evidence.get("text") if value is None else value


def readable(value):
    if isinstance(value, str):
        try:
            return readable(json.loads(value))
        except (ValueError, TypeError):
            return value
    if isinstance(value, dict):
        return "\n".join(f"{key}: {readable(item)}" for key, item in value.items()
                         if item is not None and item != "")
    if isinstance(value, list):
        return "\n\n".join(readable(item) for item in value)
    return str(value)


def rich_table(title, rows, columns=None):
    from rich.table import Table
    from rich.text import Text
    rows = list(rows)
    columns = columns or (list(rows[0]) if rows else ["Información"])
    table = Table(title=title, show_lines=True, expand=True)
    for key in columns:
        table.add_column(key, overflow="fold")
    for row in rows:
        table.add_row(*(Text("—" if row.get(key) is None else readable(row[key])) for key in columns))
    if not rows:
        table.add_row(Text("Sin registros para este alcance."), *(Text("") for _ in columns[1:]))
    return table


class Report:
    """Rich display is explicit in scripts and automatic in a notebook's last expression."""
    def show(self, *, view="summary"):
        from rich.console import Console
        Console().print(self._render(view))

    def __rich__(self):
        return self._render("summary")

    def _repr_html_(self):
        from rich.console import Console
        from io import StringIO
        console = Console(file=StringIO(), record=True, width=110, force_jupyter=False)
        console.print(self)
        return console.export_html(inline_styles=True, code_format='<pre style="overflow-x:auto;font-family:monospace">{code}</pre>')

    def to_json(self):
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def __repr__(self):
        return f"{type(self).__name__}({self.to_dict()!r})"


@dataclass(frozen=True)
class BudgetStatus(Report):
    """Immutable budget snapshot; stable machine keys, localized display."""
    id: str
    name: str
    limit: int
    used: int

    @property
    def remaining(self) -> int:
        return self.limit - self.used

    @property
    def exhausted(self) -> bool:
        return self.remaining == 0

    def to_dict(self):
        return {**asdict(self), "remaining": self.remaining, "exhausted": self.exhausted}

    def _render(self, view):
        if view != "summary":
            raise ValueError("BudgetStatus supports only view='summary'")
        return rich_table("Presupuesto · " + self.name, [{
            "Límite": self.limit, "Usados": self.used, "Disponibles": self.remaining,
            "Agotado": "Sí" if self.exhausted else "No",
        }])


@dataclass(frozen=True)
class ExecutionSummary:
    id: str
    name: str
    kind: str | None
    status: str | None
    started_at: str
    finished_at: str | None
    source: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    model_requests: int | None
    sdk_requests: int | None

    def to_dict(self):
        return asdict(self)


class History(Report, Sequence):
    def __init__(self, items, *, timezone, limit=20, offset=0):
        self._all = tuple(items)
        self._limit, self._offset = limit, offset
        self._items = self._all[offset:offset + limit]
        self.timezone = timezone

    def __len__(self):
        return len(self._items)

    def __getitem__(self, index):
        return self._items[index]

    @property
    def total(self):
        return len(self._all)

    @property
    def has_more(self):
        return self._offset + len(self) < self.total

    def next_page(self):
        return History(self._all, timezone=self.timezone, limit=self._limit,
                       offset=self._offset + self._limit)

    def to_dict(self):
        return {"items": [item.to_dict() for item in self], "total": self.total,
                "has_more": self.has_more, "timezone": self.timezone}

    def _render(self, view):
        if view != "summary":
            raise ValueError("History supports only view='summary'")
        rows = []
        for item in self:
            local = datetime.fromisoformat(item.started_at.replace("Z", "+00:00")).astimezone(ZoneInfo(self.timezone))
            rows.append({"Fecha local": local.isoformat(timespec="seconds"), "Ejecución": item.name,
                         "Estado": item.status, "Tokens": item.total_tokens,
                         "Peticiones modelo": item.model_requests, "ID": item.id})
        return rich_table(f"Histórico · persona/Space · {len(self)} de {self.total} · {self.timezone}", rows)


class Usage(Report):
    def __init__(self, entries, *, scope, group_by=None, reservations=None, timezone="America/Mexico_City"):
        self.scope = scope
        self.execution_count = len(entries)
        self.missing_tokens = sum(item.total_tokens is None for item in entries)
        self.missing_model_requests = sum(item.model_requests is None for item in entries)
        for key in metrics({}):
            values = [getattr(item, key) for item in entries if getattr(item, key) is not None]
            setattr(self, key, sum(values) if values else None)
        self.reservations = dict(reservations or {})
        self.groups = []
        if group_by:
            grouped = {}
            for item in entries:
                key = item.name if group_by == "name" else datetime.fromisoformat(item.started_at.replace("Z", "+00:00")).astimezone(ZoneInfo(timezone)).date().isoformat()
                grouped.setdefault(key, []).append(item)
            for label, items in sorted(grouped.items()):
                report = Usage(items, scope=str(label))
                self.groups.append({"group": label, "executions": len(items),
                                    **{k: getattr(report, k) for k in metrics({})}})

    def to_dict(self):
        return deepcopy({"scope": self.scope, "execution_count": self.execution_count,
                         **{key: getattr(self, key) for key in metrics({})},
                         "coverage": {"missing_tokens": self.missing_tokens,
                                      "missing_model_requests": self.missing_model_requests},
                         "groups": self.groups, "reservations": self.reservations})

    def _render(self, view):
        from rich.console import Group
        from rich.panel import Panel
        from rich.text import Text
        if view not in {"summary", "details"}:
            raise ValueError("Usage views: summary, details")
        rows = [{"Raíces": self.execution_count, "Tokens entrada": self.input_tokens,
                 "Tokens salida": self.output_tokens, "Tokens total": self.total_tokens,
                 "Peticiones modelo": self.model_requests}]
        parts = [rich_table("Consumo · " + self.scope, rows),
                 Text(f"Cobertura: {self.missing_tokens} raíces sin tokens; {self.missing_model_requests} sin peticiones al modelo. Se suman raíces únicas; no es una factura de AWS.")]
        if self.groups:
            parts.append(rich_table("Desglose", [
                {"Grupo": g["group"], "Raíces": g["executions"], "Tokens": g["total_tokens"],
                 "Peticiones modelo": g["model_requests"]} for g in self.groups]))
        if view == "details":
            parts.append(Panel(Text(f"Requests SDK, incluidas operaciones locales cuando el SDK las cuenta: {self.sdk_requests}")))
            parts.append(rich_table("Reservas de transporte históricas · no atribuibles a una ejecución concreta", [
                {"Presupuesto": name, "Intentos": count} for name, count in sorted(self.reservations.items())]))
        return Group(*parts)


class Execution(Report):
    def __init__(self, summary, payload):
        self._summary = summary
        self._payload = deepcopy(payload)
        self._evidence = self._payload.get("evidence") or {}

    def __getattr__(self, name):
        summary = self.__dict__.get("_summary")
        if summary is not None and hasattr(summary, name):
            return getattr(summary, name)
        raise AttributeError(name)

    @property
    def input(self):
        value = (self._evidence.get("meta") or {}).get("input")
        if value is None:
            history = (self._evidence.get("data") or {}).get("history", [])
            value = [item.get("record") for item in history] or None
        return deepcopy(value)

    @property
    def output(self):
        return deepcopy(evidence_output(self._evidence))

    def evidence(self):
        return deepcopy(self._evidence)

    def result(self):
        """Rehydrate a lossless SDK result without executing or changing the record."""
        from agentic_systems import RunResult
        from .errors import CaptureError
        evidence = self.evidence()
        if not evidence:
            raise CaptureError("This execution has no saved RunResult.")
        try:
            result = RunResult(**evidence)
        except (TypeError, ValueError) as error:
            raise CaptureError("Incompatible RunResult. Inspect execution.evidence().") from error
        if result.evidence() != evidence:
            raise CaptureError("Lossy RunResult conversion. Inspect execution.evidence().")
        return result

    def to_dict(self):
        return {**self._summary.to_dict(), "input": self.input, "output": self.output,
                "persisted": True}

    def activity(self):
        """Participants, messages, Tool events and declarations from this saved snapshot."""
        from ._activity import activity
        return activity(self._evidence, self._payload)

    def _render(self, view):
        from rich.console import Group
        from rich.panel import Panel
        from rich.pretty import Pretty
        from rich.text import Text
        from rich.tree import Tree
        if view == "evidence":
            return Pretty(self._evidence, expand_all=True)
        if view == "summary":
            output = self.output
            if self.kind == "environment" and isinstance(output, dict) and "outputs" in output:
                output = output["outputs"]  # Episode bookkeeping remains available through evidence().
            return Group(Panel(Text(f"{self.name} · {self.status}\nID: {self.id}")),
                         Panel(Text(readable(self.input)), title="Entrada"),
                         Panel(Text(readable(output)), title="Resultado"),
                         rich_table("Consumo reportado", [{"Tokens": self.total_tokens, "Peticiones modelo": self.model_requests}]),
                         Panel(Text(self.source), title="Recuperado de S3"))
        if view != "activity":
            raise ValueError("Execution views: summary, activity, evidence")
        tree = Tree(Text(self.name))
        def append(node, branch):
            for child in node.get("children") or []:
                meta = child.get("meta") or {}; target = branch
                if meta.get("kind") in {"agent", "system", "environment"} and not meta.get("internal"):
                    target = branch.add(Text(f"{meta.get('kind')} · {meta.get('name')} · {child.get('status')}"))
                append(child, target)
        append(self._evidence, tree)
        parts = [tree]
        for node in walk(self._evidence):
            if not node.get("messages"):
                continue
            meta = node.get("meta") or {}
            name = meta.get("agent_name") or meta.get("name") or node.get("model") or "Actor"
            incoming = meta.get("input")
            if incoming is None:
                incoming = next((m.get("content") for m in node["messages"] if m.get("role") == "user"), None)
            parts.append(Panel(Text(readable(incoming)), title=name + " · entrada"))
            parts.append(Panel(Text(readable(evidence_output(node))), title=name + " · respuesta"))
        events = []
        for event in tool_events(self._evidence):
            result = event.get("output")
            if isinstance(result, dict) and "kind" in result and "data" in result:
                result = result["data"]
            events.append({"Tool": event.get("name"), "Entrada": event.get("input"),
                           "Resultado": result, "OK": event.get("ok"), "Error": event.get("error")})
        parts.append(rich_table("Tools ejecutadas", events))
        parts.append(rich_table("Skills declaradas · no implican uso", [
            {"Owner": c["owner_name"], "Skill": c["skill_name"], "Tools": c["tools"]}
            for c in self._payload.get("capabilities") or []]))
        parts.append(rich_table("Grafos declarados · estructura, no cronología", [
            {"Owner": g["owner_name"], "Aristas": "\n".join(f"{a} → {b}" for a,b in g["edges"])}
            for g in self._payload.get("graph_definitions") or []]))
        parts.append(Text("El árbol expresa relaciones padre/hijo; no es una línea del tiempo medida."))
        return Group(*parts)


class Status(Report):
    def __init__(self, data):
        self._data = deepcopy(data)

    def to_dict(self):
        return deepcopy(self._data)

    def _render(self, view):
        if view != "summary":
            raise ValueError("Status supports only view='summary'")
        return rich_table("agentic_wallet", [{"Dato": k, "Valor": v} for k,v in self._data.items()])
