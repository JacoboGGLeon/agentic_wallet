"""Read and verify the approved Wallet release. Only the workflow can upload."""
import argparse
import json
import os
import subprocess
import time
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import release_index
import verify_systems as sdk

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "release/wallet-1.5.0.json"
PACKAGE = "packages-ubuntu-latest-3.11"
SKILL = "agentic-wallet-skill-1.5.0"
MUTATION = "wallet-mutation-results"
PAIR = "paired-sdk-candidate"
WHEEL = "agentic_wallet-1.5.0-py3-none-any.whl"
SOURCE = "agentic_wallet-1.5.0.tar.gz"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def approved(digest, run):
    m = json.loads(sdk.verified(MANIFEST.read_bytes(), digest))
    require((m["project"], m["version"], str(m["quality_run"])) ==
            ("agentic-wallet", "1.5.0", run), "Unexpected release or quality run")
    groups = m["artifacts"]
    require(set(groups) == {PACKAGE, SKILL, PAIR, MUTATION}, "Unexpected artifact set")
    require(set(groups[PACKAGE]["files"]) == {WHEEL, SOURCE}, "Unexpected package set")
    require(groups[PAIR]["files"] == {sdk.WHEEL: sdk.DIGEST}, "Unexpected Systems pin")
    require(set(groups[SKILL]["files"]) == {SKILL + ".zip"}, "Unexpected skill")
    require(set(groups[MUTATION]["files"]) == {"summary.json"}, "Missing mutation report")
    return m


def api(path):
    return subprocess.check_output(["gh", "api", "repos/JacoboGGLeon/agentic_wallet/actions/" + path])


def require_run(run_id, commit, workflow):
    run = json.loads(api(f"runs/{run_id}"))
    require((run["id"], run["head_branch"], run["event"], run["head_sha"], run["path"],
             run["conclusion"]) == (run_id, "main", "push", commit,
                                     f".github/workflows/{workflow}.yml", "success"),
            f"Unapproved {workflow} run")
    jobs = json.loads(api(f"runs/{run_id}/jobs?per_page=100"))
    count = 13 if workflow == "ci" else 1
    require(jobs["total_count"] == len(jobs["jobs"]) == count and
            all(j["conclusion"] == "success" for j in jobs["jobs"]), "Incomplete checks")


def artifact(name, spec, run_id):
    path = f"artifacts/{spec['id']}"
    info = json.loads(api(path))
    require(info["workflow_run"]["id"] == run_id and info["name"] == name and
            not info["expired"], "Artifact missing, expired or from another run")
    return api(path + "/zip")


def verify_bundle(name, spec, raw, commit):
    with ZipFile(BytesIO(sdk.verified(raw, spec["sha256"]))) as z:
        if name in (PACKAGE, PAIR):
            require(sorted(z.namelist()) == sorted(spec["files"]), "Unexpected files")
        files = {n: sdk.verified(z.read(n), h) for n, h in spec["files"].items()}
    if name == MUTATION:
        report = json.loads(files["summary.json"])
        require(report["commit"] == commit and report["systems"] == sdk.COMMIT and
                report["total"] == report["killed"] == 25 and report["survived"] == 0,
                "Mutation results do not match")
    return files


def prepare(m):
    require_run(m["quality_run"], m["commit"], "ci")
    require_run(m["mutation_run"], m["commit"], "mutation")
    for name, spec in m["artifacts"].items():
        run = m["mutation_run" if name == MUTATION else "quality_run"]
        raw = artifact(name, spec, run)
        files = verify_bundle(name, spec, raw, m["commit"])
        print("Verified", name, spec["files"])
        if name == PACKAGE:
            packages = files
    out = Path("dist")
    out.mkdir()
    for filename, data in packages.items():
        (out / filename).write_bytes(data)


def reconcile(expected, entries):
    if entries is None:
        return "absent"
    observed = {n: item["digests"]["sha256"] for n, item in entries.items()}
    if any(expected.get(n) != h for n, h in observed.items()):
        return "divergent"
    return "identical" if observed == expected else "partial"


def check_index(expected, mode):
    systems = release_index.release("agentic-systems", "2.2.0")
    ready = systems is not None
    if ready:
        require(sdk.WHEEL in systems, "Missing published Systems wheel")
        release_index.download(systems[sdk.WHEEL], sdk.DIGEST)
    print("Public Systems wheel verified:", ready)
    require(ready or mode == "preview", "Systems must be published first")
    for attempt in range(6):
        entries = release_index.release("agentic-wallet", "1.5.0")
        state = reconcile(expected, entries)
        print("Wallet on PyPI:", state)
        if state == "identical":
            for n, digest in expected.items():
                release_index.download(entries[n], digest)
            return state
        require(state == "absent", f"Blocked Wallet release: {state}")
        if mode != "post":
            return state
        if attempt < 5:
            time.sleep(10)
    raise ValueError("Wallet is absent after upload")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["preview", "pre", "post"])
    args = parser.parse_args()
    m = approved(os.environ["MANIFEST_SHA256"], os.environ["QUALITY_RUN_ID"])
    if args.mode != "post":
        prepare(m)
    state = check_index(m["artifacts"][PACKAGE]["files"], args.mode)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
        print(f"state={state}", file=out)


if __name__ == "__main__":
    main()
