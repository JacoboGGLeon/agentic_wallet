"""Read-only PyPI checks shared by CI and release promotion."""
import hashlib
import json
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import urlopen


def release(project, version):
    try:
        with urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=30) as response:
            data = json.load(response)
    except HTTPError as exc:
        exc.close()
        if exc.code == 404:
            return None
        raise
    if (data["info"]["name"], data["info"]["version"]) != (project, version):
        raise ValueError("Unexpected PyPI release")
    entries = {item["filename"]: item for item in data["urls"]}
    if len(entries) != len(data["urls"]) or any(item["yanked"] for item in entries.values()):
        raise ValueError("Duplicate or yanked distribution")
    return entries


def download(item, expected):
    url = urlsplit(item["url"])
    if url.scheme != "https" or url.netloc != "files.pythonhosted.org":
        raise ValueError("Unexpected distribution host")
    if item["digests"]["sha256"] != expected:
        raise ValueError("Index digest differs from approved digest")
    with urlopen(item["url"], timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Downloaded distribution differs from approved bytes")
    return data
