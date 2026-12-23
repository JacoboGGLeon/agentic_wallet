"""Validate the immutable PUB5 input before installing or sharing the SDK."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

COMMIT = "4e2864d7c0e4b4487ae0d0d22d2616e8af5b4a54"
ARCHIVE = "0205bd2cf29956205609a3917898c16a8c496e88d2299c6654d1ac156dff1c45"
MANIFEST = "be51a5b18c63add7e81e5eb27d15e6ba3a2b984dfce18578d5dd73400404ae0d"
WHEEL = "agentic_systems-2.2.0-py3-none-any.whl"
DIGEST = "cea4c06737e5035c396f707308b29727e7760af3117d763a517299c87c878a26"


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
                ["gh", "api", "repos/JacoboGGLeon/agentic_systems/actions/artifacts/17609161418/zip"],
                stdout=stream, check=False,
            )
        if result.returncode == 0:
            extract(path, destination)
            return
    print("PUB5 unavailable. Checking the pinned public wheel.")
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
