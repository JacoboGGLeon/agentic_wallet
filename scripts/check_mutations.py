"""Offline, deterministic fault injection in disposable copies of Wallet.

Each tuple identifies a single source edit and its regression test. A new source
shape requires review. Only failures in tests green on the original count.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "Agentic_Systems_Wallet_1.4.2"
PACKAGE = PROJECT / "library/agentic_wallet"
REPORT = ROOT / "mutation-results"
BUDGET = "storage_boundaries::test_budget_boundaries"
LOCAL = "storage_boundaries::test_local_immutable_record"
S3 = "storage_boundaries::test_s3_ownership_and_conditional_create"
HISTORY = "wallet_shortcuts::test_latest_and_result"
CONTEXT = "wallet_contexts::test_global_nested_and_read_only"
DIRECT = "wallet_contexts::test_direct_and_nested_tools"
ADAPTER = "integrations/agentic_systems"

# id, module, original, replacement, test selector
MUTATIONS = [
    ("skip-first", "budget", "sum(self._uri(slot) in existing for slot in range(1,",
     "sum(self._uri(slot) in existing for slot in range(2,", BUDGET),
    ("omit-final-slot", "budget", "for slot in range(1, self.limit + 1):",
     "for slot in range(1, self.limit):", BUDGET),
    ("exceed-limit", "budget", "for slot in range(1, self.limit + 1):",
     "for slot in range(1, self.limit + 2):", BUDGET),
    ("invert-remaining", "budget", "self.limit - self.used()", "self.limit + self.used()", BUDGET),
    ("reject-equal", "budget", "if remaining < minimum:", "if remaining <= minimum:", BUDGET),
    ("accept-zero", "budget", "or minimum < 1:", "or minimum < 0:", BUDGET),
    ("accept-bool", "budget", "type(minimum) is not int", "not isinstance(minimum, int)", BUDGET),
    ("free-retry", "_transport", "        budget.reserve()", "        pass",
     "wallet_shortcuts::test_default_budget"),
    ("duplicate-charge", "_transport", "        budget.reserve()", "        budget.reserve(); budget.reserve()",
     "wallet_shortcuts::test_default_budget"),
    ("oldest-root", "_api", "summary, event = selected[0]", "summary, event = selected[-1]", HISTORY),
    ("lossy-result", "_reports", "if result.evidence() != evidence:", "if False:", HISTORY),
    ("scope-drift", "_api", "if (person, domain, space) !=", "if False and (person, domain, space) !=",
     "storage_boundaries::test_identity_change"),
    ("capture-reader", "_api", "if not self._writable:\n            raise ReadOnlyError(\"A read-only wallet",
     "if False:\n            raise ReadOnlyError(\"A read-only wallet", CONTEXT),
    ("retain-block", "_api", "_BLOCK.reset(lease.token)", "pass", CONTEXT),
    ("ignore-task", "_api", "lease.wallet if lease is not None and lease.active else None",
     "None", "wallet_contexts::test_concurrent_contexts"),
    ("empty-path", "_api", "or not str(path).strip()", "", "wallet_shortcuts::test_destination_precedence"),
    ("empty-evidence", ADAPTER, 'terminal["evidence"] = result.evidence()', 'terminal["evidence"] = {}', DIRECT),
    ("nested-roots", ADAPTER, "if _ACTIVE.get():\n            _capture_capabilities(self)\n            return original",
     "if False:\n            _capture_capabilities(self)\n            return original", DIRECT),
    ("omit-async-finish", ADAPTER, "_, cancellation = await _io(_finish, wallet, call_id, payload, result=result)",
     "cancellation = None", "wallet_contexts::test_tool_context_receipts"),
    ("positional-context", ADAPTER, "context.kind == inspect.Parameter.KEYWORD_ONLY and ", "",
     "wallet_contexts::test_tool_signatures_reject_incompatible_context"),
    ("local-overwrite", "_local", "if target.exists():", "if False:", LOCAL),
    ("local-cross-wallet", "_local", "not path.is_relative_to(self._directory.resolve()) or ", "", LOCAL),
    ("s3-overwrite", "_storage", 'IfNoneMatch="*",', "", S3),
    ("s3-cross-bucket", "_storage", "bucket != self._bucket or ", "", S3),
    ("s3-cross-owner", "_storage", "not key.startswith(self._prefix) or ", "", S3),
]

BOOT = """
import sys, pathlib, pytest
sys.path.insert(0, sys.argv[1])
import agentic_wallet
if pathlib.Path(agentic_wallet.__file__).resolve().parent != pathlib.Path(sys.argv[1]) / 'agentic_wallet':
    raise RuntimeError('Wrong Wallet under test')
sys.exit(pytest.main(sys.argv[2:]))
"""


def digest(source):
    return hashlib.sha256(source.encode()).hexdigest()


def exercise(folder, label, selectors):
    xml = REPORT / (label + ".xml")
    command = [sys.executable, "-B", "-c", BOOT, str(folder), "-q", "--tb=short",
               "--junitxml", str(xml), *(str(PROJECT / "tests" / ("test_" + s)) for s in selectors)]
    env = dict(os.environ, AWS_EC2_METADATA_DISABLED="true", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
               AGENTIC_WALLET_CONFIG=str(folder / "settings.json"))
    with (REPORT / (label + ".log")).open("w", encoding="utf-8") as log:
        proc = subprocess.run(command, cwd=folder, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=120)
    if proc.returncode not in (0, 1) or not xml.is_file():
        raise RuntimeError(f"{label}: test process failed ({proc.returncode})")
    cases = ElementTree.parse(xml).findall(".//testcase")
    if not cases or any(c.find("error") is not None or c.find("skipped") is not None for c in cases):
        raise RuntimeError(f"{label}: incomplete tests or collection/setup errors")
    tests = {c.get("name") for c in cases}
    failures = [c.get("name") for c in cases if c.find("failure") is not None]
    if bool(proc.returncode) != bool(failures):
        raise RuntimeError(f"{label}: inconsistent exit status")
    return tests, failures


def main():
    REPORT.mkdir(exist_ok=False)
    rows = []
    selectors = sorted({s.replace("::", ".py::") for *_, s in MUTATIONS})
    if not selectors or len({m[0] for m in MUTATIONS}) != len(MUTATIONS):
        raise RuntimeError("Empty or duplicate mutation catalog")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        copy = folder / "agentic_wallet"
        shutil.copytree(PACKAGE, copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        baseline, failures = exercise(folder, "baseline", selectors)
        if failures:
            raise RuntimeError(f"Baseline failed: {failures}")
        for label, module, old, new, selector in MUTATIONS:
            target = copy / (module + ".py")
            original = target.read_text(encoding="utf-8")
            if original.count(old) != 1:
                raise RuntimeError(f"{label}: expected one source match")
            changed = original.replace(old, new)
            if ast.dump(ast.parse(original)) == ast.dump(ast.parse(changed)):
                raise RuntimeError(f"{label}: unchanged syntax tree")
            target.write_text(changed, encoding="utf-8")
            try:
                tests, failed = exercise(folder, label, [selector.replace("::", ".py::")])
            finally:
                target.write_text(original, encoding="utf-8")
            if not tests <= baseline:
                raise RuntimeError(f"{label}: unexpected test selection")
            status = "killed" if failed else "survived"
            print(label, status, flush=True)
            rows.append(dict(id=label, module=module, original=digest(original), mutant=digest(changed),
                             status=status, failed=failed, test=selector))
    killed = sum(r["status"] == "killed" for r in rows)
    report = dict(commit=os.getenv("GITHUB_SHA"), systems=os.getenv("SYSTEMS_SHA"),
                  baseline=sorted(baseline), total=len(rows),
                  killed=killed, survived=len(rows) - killed, mutations=rows)
    (REPORT / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"{killed}/{len(rows)} targeted mutants killed")
    if killed != len(MUTATIONS):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
