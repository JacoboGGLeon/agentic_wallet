"""Validate the immutable SK3 input before installing or sharing the SDK."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

COMMIT = "84c8ad9211e12d13234f8476ac7b0ee2592927a4"
ARCHIVE = "260bcfd1ae2e3ccbcff2108d8d4a29a35972cb3f4cfce66084308bfbc8199a29"
MANIFEST = "754af9e0d7c8290a1ab397184517f5b198a9585d65f75f05220ce2e3612fcd90"
WHEEL = "agentic_systems-2.2.0-py3-none-any.whl"
DIGEST = "e5182f4338e949ab84b311dd628b3ed383d552a333158ec4303036edd91b1c10"


def verified(data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Systems integrity check failed, expected {digest}")
    return data


def extract(path, destination):
    verified(path.read_bytes(), ARCHIVE)
    with ZipFile(path) as archive:
        manifest = json.loads(verified(archive.read("release-manifest.json"), MANIFEST))
        if (manifest["project"], manifest["version"], manifest["commit_sha"]) != (
            "agentic-systems", "2.2.0", COMMIT
        ):
            raise ValueError("Unexpected Systems candidate")
        entry, = [a for a in manifest["artifacts"] if a["filename"] == WHEEL]
        if entry["sha256"] != DIGEST or entry["kind"] != "bdist_wheel":
            raise ValueError("Unexpected Systems wheel")
        data = verified(archive.read(WHEEL), DIGEST)
    destination.mkdir()
    (destination / WHEEL).write_bytes(data)


def fetch(destination):
    """Use the sealed archive, or its exact public wheel after artifact expiry."""
    import subprocess
    from tempfile import TemporaryDirectory
    from release_index import download, release

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "pub5.zip"
        with path.open("wb") as stream:
            result = subprocess.run(
                ["gh", "api", "repos/JacoboGGLeon/agentic_systems/actions/artifacts/17857493794/zip"],
                stdout=stream, check=False,
            )
        if result.returncode == 0:
            extract(path, destination)
            return
    print("SK3 unavailable. Checking the pinned public wheel.")
    index = release("agentic-systems", "2.2.0")
    if not index or WHEEL not in index:
        raise ValueError("Sealed Systems wheel unavailable")
    data = download(index[WHEEL], DIGEST)
    destination.mkdir()
    (destination / WHEEL).write_bytes(data)


if __name__ == "__main__":
    import os
    import sys

    if os.environ.get("SYSTEMS_SHA", COMMIT) != COMMIT:
        raise ValueError("Systems commit differs from the seal")

    directory = Path("sdk-dist")
    if sys.argv[1:] == ["--fetch"]:
        fetch(directory)
    elif len(sys.argv) == 2:
        extract(Path(sys.argv[1]), directory)
    wheel, = directory.glob("*.whl")
    if wheel.name != WHEEL:
        raise ValueError("Unexpected Systems filename")
    verified(wheel.read_bytes(), DIGEST)
    print(f"Verified Systems {COMMIT} {WHEEL} sha256={DIGEST}")
