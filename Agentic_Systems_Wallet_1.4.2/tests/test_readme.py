"""Run the README as separate offline scripts against the installed wheel."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
LOADER = """import sys
def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo"}:
        raise RuntimeError("Unexpected network request in README")
sys.addaudithook(offline)
"""


def test_advanced_invoice(tmp_path):
    source = (ROOT / "INVOICE_AUDIT.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)\n```", source, re.S)
    assert len(blocks) == 6
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTIC_WALLET_")}
    env["AGENTIC_WALLET_CONFIG"] = str(tmp_path / "config.json")
    env["AWS_EC2_METADATA_DISABLED"] = "true"
    check_stop = """
before = wallet.history().total
assert before in (3, 6)
assert audit.run(invoice).ok
assert wallet.history().total == before
"""
    output = []
    for selection in (
        blocks[:3] + [check_stop],
        blocks[3:5],
        blocks[:3] + blocks[5:],
        blocks[3:5],
    ):
        process = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-c", LOADER + "\n".join(selection)],
            cwd=tmp_path, env=env, check=True, timeout=90,
            stdout=subprocess.PIPE, encoding="utf-8",
        )
        output.extend(process.stdout.splitlines())
    shown = re.findall(r"```text\n(.*?)\n```", source, re.S)
    assert len(shown) == 3
    assert [line for line in output if line in shown] == [
        shown[0], shown[1], shown[0], shown[2], shown[1],
    ]
    ids = (tmp_path / "invoice-ids.txt").read_text(encoding="utf-8").splitlines()
    assert len(set(ids)) == 2


def test_installed_readme(tmp_path):
    from importlib.metadata import distribution

    source = (ROOT / "docs/history/README_LONDON_220.md").read_text(encoding="utf-8")
    story = source.split("<!-- london-start -->")[1].split("<!-- london-end -->")[0]
    source = source.replace(story, "")
    blocks = re.findall(r"```python\n(.*?)\n```", source, re.S)
    quick, standalone, receipt, lineage, usage, budget, runtime, storage, save_quote, read_quote = blocks
    shown = re.findall(r"```text\n(.*?)\n```", source, re.S)
    assert len(shown) == 5
    assert distribution("agentic-systems").version == "2.2.0"
    sdk = (ROOT / "docs/history/SYSTEMS_LONDON_220.md").read_text(encoding="utf-8")
    legacy = re.sub(r"<!-- london-start -->.*?<!-- london-end -->", "", sdk, flags=re.S)
    lesson = re.findall(r"```python\n(.*?)\n```", legacy, re.S)
    assert "def save_shift()" in lesson[-1]
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTIC_WALLET_")}
    env["AWS_EC2_METADATA_DISABLED"] = "true"

    def run(*parts):
        return subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-c", LOADER + "\n".join(parts)],
            cwd=folder, env=env, check=True, timeout=90,
            stdout=subprocess.PIPE, encoding="utf-8",
        ).stdout.strip()

    folder = tmp_path / "marisol"
    folder.mkdir()
    env["AGENTIC_WALLET_CONFIG"] = str(folder / "config.json")
    writer, reader = re.findall(r"```python\n(.*?)\n```", story, re.S)
    run(writer)
    expected, = re.findall(r"```text\n(.*?)\n```", story, re.S)
    assert run(reader) == run(reader) == expected

    folder = tmp_path / "london"
    folder.mkdir()
    env["AGENTIC_WALLET_CONFIG"] = str(folder / "config.json")
    quote_tool, = [block for block in lesson if "def london_quote(" in block]
    (folder / "london.py").write_text(quote_tool, encoding="utf-8")
    run("sys.path.insert(0, '.')", save_quote)
    (folder / "london.py").unlink()
    assert run(read_quote, "assert archive.history().total == 1") == shown[4]

    for label, writer in (("wallet", standalone), ("systems", "\n".join(lesson + ["save_shift()"]))):
        folder = tmp_path / label
        folder.mkdir()
        env["AGENTIC_WALLET_CONFIG"] = str(folder / "config.json")
        run(quick, "wallet.deactivate()")
        assert run(writer).endswith("3 orders saved")
        before = (folder / "receipt.txt").read_bytes()
        for _ in range(2):
            output = run(receipt, lineage, usage,
                         "assert order.evidence() == execution.evidence()",
                         "assert order.execution_id == receipt and reader.history().total == 3")
            assert output == "\n".join(shown[:3])
        assert run(budget, runtime, storage).endswith(shown[3])
        assert run(receipt, usage) == "\n".join([shown[0], shown[2]])
        assert before == (folder / "receipt.txt").read_bytes()


def test_two_wallets_notebook_offline(tmp_path):
    notebook = json.loads((ROOT / "examples/Two_Wallets.ipynb").read_bytes())
    cells = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"]
    script = tmp_path / "two_wallets.py"
    script.write_text(LOADER + "\n\n".join(cells), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTIC_WALLET_")}
    env.update(AGENTIC_WALLET_CONFIG=str(tmp_path / "config.json"),
               AWS_EC2_METADATA_DISABLED="true", TMPDIR=str(tmp_path))
    result = subprocess.run(
        [sys.executable, "-I", "-X", "utf8", str(script)], env=env, cwd=tmp_path,
        check=True, stdout=subprocess.PIPE, encoding="utf-8", timeout=120,
    )
    assert result.stdout.splitlines()[-2:] == ["Historial personal 1", "Historial de la tienda 2"]

def test_tokyo_readme_and_fresh_process(tmp_path):
    source = (ROOT / "README.md").read_text(encoding="utf-8")
    notebook = json.loads((ROOT / "docs/tokyo/Agentic_Wallet_Tokyo_Illustrated.ipynb").read_bytes())
    evidence = json.loads((ROOT / "docs/tokyo/Agentic_Wallet_Tokyo_Illustrated.executed.ipynb").read_bytes())
    cells = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"]
    blocks = re.findall(r"```python\n(.*?)\n```", source, re.S)
    assert len(cells) == 16 and all(cell.strip() in [b.strip() for b in blocks] for cell in cells)
    verification, = ["".join(c["source"]) for c in evidence["cells"]
                     if c["cell_type"] == "code" and c["metadata"].get("kind") == "verification"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTIC_WALLET_")}
    env.update(AGENTIC_WALLET_CONFIG=str(tmp_path / "config.json"),
               AWS_EC2_METADATA_DISABLED="true", TMPDIR=str(tmp_path))
    # Also block network in the fresh Python process used for evidence verification.
    child_guard = tmp_path / "guard"
    child_guard.mkdir()
    (child_guard / "sitecustomize.py").write_text(LOADER, encoding="utf-8")
    env["PYTHONPATH"] = str(child_guard)
    # Main lesson is standalone and does not invoke inference. Final cell independently checks persistence.
    script = tmp_path / "tokyo.py"
    script.write_text(LOADER + "\n\n".join(cells + [verification]), encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", "-X", "utf8", str(script)],
                         env=env, cwd=tmp_path, check=True, timeout=180,
                         stdout=subprocess.PIPE, encoding="utf-8")
    shown = re.findall(r"```text\n(.*?)\n```", source, re.S)
    expected = "\n".join(shown)
    assert run.stdout.strip().startswith(expected)
    assert "Fresh process: original evidence matches; both histories unchanged; budget remains 2." in run.stdout
    assert "Wrong-store ID and failed receipt rejected; original evidence unchanged." in run.stdout
