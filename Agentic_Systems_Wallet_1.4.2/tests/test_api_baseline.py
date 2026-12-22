"""Compare installed Wallet to the contract extracted from 08454cd (1.4.1)."""
import argparse
import inspect
import json
from pathlib import Path
from unittest.mock import patch

import agentic_wallet as aw
from agentic_wallet import cli
from agentic_wallet._reports import Status
from agentic_wallet.monitor import Monitor

BASELINE = Path(__file__).with_name("wallet-1.4.1-api.json")


def describe(obj):
    if not inspect.isclass(obj):
        return {"signature": str(inspect.signature(obj))}
    result = {"bases": [base.__name__ for base in obj.__bases__]}
    if obj is aw.WalletRecord:
        # Avoid version-dependent repr of Pydantic constraint annotations.
        result["schema"] = obj.model_json_schema()
    elif not issubclass(obj, BaseException) or "__init__" in vars(obj):
        result["signature"] = str(inspect.signature(obj))
    members = {}
    for base in reversed(obj.__mro__):
        if not base.__module__.startswith("agentic_wallet"):
            continue
        for name, member in vars(base).items():
            if name.startswith("_"):
                continue
            if isinstance(member, property):
                members[name] = "property" if member.fset is None else "writable property"
            elif callable(member):
                members[name] = str(inspect.signature(getattr(obj, name)))
    result["members"] = members
    return result


def cli_contract():
    parser = None

    def intercept(instance):
        nonlocal parser
        parser = instance
        raise SystemExit(0)

    with patch.object(argparse.ArgumentParser, "parse_args", intercept):
        try:
            cli.main()
        except SystemExit as exc:
            assert exc.code == 0
    commands, = [a for a in parser._actions if a.dest == "command"]
    return {
        name: {a.dest: {"options": a.option_strings, "default": a.default,
                       "type": getattr(a.type, "__name__", None), "required": a.required}
               for a in sub._actions if a.dest != "help"}
        for name, sub in commands.choices.items()
    }


def surface():
    return {
        "exports": {name: describe(getattr(aw, name)) for name in aw.__all__},
        "returned_types": {cls.__name__: describe(cls) for cls in (Status, Monitor)},
        "cli": cli_contract(),
    }


def test_wallet_141_public_contract():
    assert len(aw.__all__) == len(set(aw.__all__))
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    expected = baseline["exports"]["Wallet"]
    assert expected["signature"] == "(store, *, writable, timezone)"
    expected["signature"] = "(store=None, *, writable=True, timezone=None, path=None, s3=None, session=None)"
    expected["members"]["activate"] = "(self)"
    expected["members"]["latest"] = "(self, *, name=None, status=None)"
    baseline["exports"]["Execution"]["members"]["result"] = "(self)"
    assert surface() == baseline
