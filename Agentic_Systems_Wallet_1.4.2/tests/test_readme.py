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
    assert len(blocks) == 8
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTIC_WALLET_")}
    env["AGENTIC_WALLET_CONFIG"] = str(tmp_path / "config.json")
    env["AWS_EC2_METADATA_DISABLED"] = "true"
    for selection in (blocks[:3], blocks[3:5], blocks[:3] + blocks[5:], blocks[3:5]):
        subprocess.run(
            [sys.executable, "-I", "-X", "utf8", "-c", LOADER + "\n".join(selection)],
            cwd=tmp_path, env=env, check=True, timeout=90,
        )
    ids = (tmp_path / "delivery-ids.txt").read_text(encoding="utf-8").splitlines()
    assert len(set(ids)) == 2
