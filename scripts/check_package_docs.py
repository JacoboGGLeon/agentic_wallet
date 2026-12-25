"""Check the public description as packaged, without uploading distributions."""
from email import message_from_bytes
from pathlib import Path
import re
import json
import sys
import tarfile
import zipfile

from markdown_it import MarkdownIt
from readme_renderer.markdown import render


ROOT = Path(__file__).resolve().parents[1]


def check_description(dist, package):
    source = (ROOT / "README.md").read_text(encoding="utf-8")
    import hashlib

    def static_image(match):
        diagram = match[1]
        key = hashlib.sha256(diagram.encode()).hexdigest()[:16]
        file = f"docs/assets/flow-{key}.png"
        assert (ROOT / file).read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), file
        title = re.search(r"accTitle: (.+)", diagram)[1]
        return f"![{title}](https://raw.githubusercontent.com/JacoboGGLeon/{package}/main/{file})"

    description, count = re.subn(r"^```mermaid\n(.*?)\n```$", static_image, source, flags=re.M | re.S)
    assert count >= 2
    assert description == (ROOT / "README.pypi.txt").read_text(encoding="utf-8")
    assert render(description).count("/docs/assets/flow-") == count
    print(f"{count} Mermaid diagrams matched to PyPI images")
    wheel, = dist.glob(f"{package}-*.whl")
    sdist, = dist.glob(f"{package}-*.tar.gz")
    with zipfile.ZipFile(wheel) as archive:
        metadata, = (p for p in archive.namelist() if p.endswith(".dist-info/METADATA"))
        wheel_bytes = archive.read(metadata)
    with tarfile.open(sdist) as archive:
        info, = (p for p in archive.getnames() if p.count("/") == 1 and p.endswith("/PKG-INFO"))
        source_bytes = archive.extractfile(info).read()
    for raw in (wheel_bytes, source_bytes):
        message = message_from_bytes(raw)
        assert message["Description-Content-Type"].startswith("text/markdown")
        body = message.get_payload(decode=True).decode("utf-8").replace("\r\n", "\n")
        assert body.rstrip() == description.rstrip(), message["Name"]
    for html in (MarkdownIt("gfm-like").render(source), render(description)):
        assert html and "<h1" in html and "<table>" in html and "<pre" in html
        assert "from zero to hero" in html.lower() and "Installation" in html
    for target in re.findall(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"', source):
        link = target[0] or target[1]
        assert link.startswith(("https://", "#")), link
    print(f"{package}: wheel, sdist, GitHub Flavored Markdown and PyPI description checked")


def check_guides():
    source = (ROOT / "README.md").read_bytes()
    assert source == (ROOT / "Agentic_Systems_Wallet_1.4.2/library/README.md").read_bytes()
    if len(sys.argv) > 2:
        paired, = Path(sys.argv[2]).glob("agentic_systems-*.whl")
        with zipfile.ZipFile(paired) as archive:
            info, = (p for p in archive.namelist() if p.endswith(".dist-info/METADATA"))
            sdk = message_from_bytes(archive.read(info)).get_payload(decode=True).decode()
        import ast
        notebook = json.loads((ROOT / "docs/tokyo/Agentic_Wallet_Tokyo_Illustrated.ipynb").read_text(encoding="utf-8"))
        shared, = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"
                   and "".join(c["source"]).startswith("@toolkit.tool\ndef subtotal")]
        sdk_blocks = re.findall(r"```python\n(.*?)\n```", sdk.replace("\r\n", "\n"), re.S)
        available = {ast.dump(node, include_attributes=False) for block in sdk_blocks for node in ast.parse(block).body}
        assert all(ast.dump(node, include_attributes=False) in available for node in ast.parse(shared).body)
    logo = (ROOT / "Agentic_Systems_Wallet_1.4.2/library/agentic_wallet/assets/agentic-systems-wallet.png")
    assert logo.read_bytes() == (ROOT / "skills/agentic-wallet/assets/agentic-wallet.png").read_bytes()
    repo = "https://github.com/JacoboGGLeon/agentic_wallet/"
    prefixes = (repo + "blob/main/", repo + "tree/main/",
                "https://raw.githubusercontent.com/JacoboGGLeon/agentic_wallet/main/")
    pages = [*ROOT.glob("*.md"), *ROOT.joinpath("skills").rglob("*.md")]
    for page in pages:
        text = page.read_text(encoding="utf-8")
        for md, html in re.findall(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"', text):
            url, _, anchor = (md or html).partition("#")
            for prefix in prefixes:
                if url.startswith(prefix):
                    path = ROOT / url.removeprefix(prefix)
                    break
            else:
                if "://" in url:
                    continue
                path = page.parent / url if url else page
            assert path.exists(), (page, url)
            if anchor:
                headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
                assert anchor in {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}, anchor
    print("Wallet README copies, links, anchors and original logo verified")


if __name__ == "__main__":
    check_guides()
    check_description(Path(sys.argv[1]), "agentic_wallet")
