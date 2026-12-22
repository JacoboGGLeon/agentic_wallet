"""Run the README as separate offline scripts against the installed wheel."""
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


def test_installed_readme(tmp_path):
    source = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)\n```", source, re.S)
    assert len(blocks) == 9
    quickstart, *blocks = blocks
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
        [quickstart + "\nwallet.deactivate()"],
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
