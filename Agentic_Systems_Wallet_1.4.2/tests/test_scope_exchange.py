"""Validate documented exchange separately from native Wallet storage."""
import re
from pathlib import Path

import pytest
import test_native_api as fixture
from agentic_wallet import _storage


def test_local_and_studio_keep_separate_histories_and_budgets(tmp_path, monkeypatch):
    uri = f"s3://offline-wallet-tests/exchange/{tmp_path.parent.name}/{tmp_path.name}/"
    docs = (Path(__file__).resolve().parents[2] / "PORTABILITY.md").read_text(encoding="utf-8")
    section = docs.split("## Intercambiar evidencia")[1].split("## Presupuesto")[0]
    export, verify = re.findall(r"```python\n(.*?)\n```", section, re.S)
    monkeypatch.chdir(tmp_path)
    locations = [tmp_path / "no-studio", fixture.metadata]
    for count, metadata in enumerate(locations, 1):
        monkeypatch.setattr(_storage, "_STUDIO_METADATA", metadata)
        with fixture.aw.capture(s3=uri) as writer:
            assert writer.history().total == 0
            result = fixture.agent.run({"x": count})
            assert result.ok
            budget = writer.budget(name="scope", limit=3)
            assert budget.used() == 0
            for _ in range(count):
                budget.reserve()
        source = {"wallet": fixture.aw.open(s3=uri), "execution_id": result.execution_id}
        folder = tmp_path / str(count)
        folder.mkdir()
        monkeypatch.chdir(folder)
        exec(export, source)
        monkeypatch.setattr(_storage, "_STUDIO_METADATA", locations[2-count])
        destination = {"expected_sha256": source["hashlib"].sha256(source["payload"]).hexdigest(),
                       "expected_id": result.execution_id}
        exec(verify, destination)
        assert destination["snapshot"] == result.evidence()
        with pytest.raises(ValueError, match="Unexpected execution"):
            exec(verify, dict(destination, expected_id="wrong"))
        with pytest.raises(ValueError, match="Unexpected file digest"):
            exec(verify, dict(destination, expected_sha256="wrong"))
    for count, metadata in enumerate(locations, 1):
        monkeypatch.setattr(_storage, "_STUDIO_METADATA", metadata)
        with fixture.aw.capture(s3=uri) as writer:
            assert writer.history().total == 1
            assert writer.budget(name="scope", limit=3).used() == count
