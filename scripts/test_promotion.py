"""Offline checks for the release decision and artifact boundaries."""
import hashlib
import json
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

import promote_wallet as w
import release_index as index
import verify_systems as sdk


class PromotionTests(unittest.TestCase):
    def setUp(self):
        self.expected = {"wheel": "abc", "source": "def"}
        self.entries = {n: {"digests": {"sha256": h}} for n, h in self.expected.items()}

    def test_manifest(self):
        digest = hashlib.sha256(w.MANIFEST.read_bytes()).hexdigest()
        run = str(json.loads(w.MANIFEST.read_bytes())["quality_run"])
        # SK4 is being built. The previous seal must not authorize this pair.
        with self.assertRaisesRegex(ValueError, "Unexpected Systems pin"):
            w.approved(digest, run)
        for values in [("0" * 64, run), (digest, "0")]:
            with self.assertRaises(ValueError):
                w.approved(*values)

    def test_absent(self):
        with patch.object(index, "release", return_value=None):
            self.assertEqual(w.check_index(self.expected, "preview"), "absent")
            with self.assertRaisesRegex(ValueError, "Systems must"):
                w.check_index(self.expected, "pre")

    def test_present(self):
        with patch.object(index, "release", side_effect=[{sdk.WHEEL: {}}, self.entries]), \
                patch.object(index, "download") as download:
            self.assertEqual(w.check_index(self.expected, "pre"), "identical")
            self.assertEqual(download.call_count, 3)

    def test_partial_and_divergent_block(self):
        for entries, reason in [({}, "partial"), ({"wheel": self.entries["wheel"]}, "partial"),
                                ({"wheel": self.entries["source"]}, "divergent"),
                                ({**self.entries, "extra": self.entries["wheel"]}, "divergent")]:
            with self.subTest(reason=reason), patch.object(index, "release", side_effect=[None, entries]):
                with self.assertRaisesRegex(ValueError, reason):
                    w.check_index(self.expected, "preview")

    def test_post_requires_downloads(self):
        with patch.object(index, "release", side_effect=[{sdk.WHEEL: {}}, None, self.entries]), \
                patch.object(index, "download") as download, patch.object(w.time, "sleep"):
            self.assertEqual(w.check_index(self.expected, "post"), "identical")
            self.assertEqual(download.call_count, 3)

    def test_only_404_means_absent(self):
        for code in [404, 403, 503]:
            with patch.object(index, "urlopen", side_effect=HTTPError("", code, "", {}, None)):
                if code == 404:
                    self.assertIsNone(index.release("agentic-wallet", "1.5.0"))
                else:
                    with self.assertRaises(HTTPError):
                        index.release("agentic-wallet", "1.5.0")

    def test_corrupt_bytes(self):
        item = {"url": "https://files.pythonhosted.org/wheel", "digests": {"sha256": sdk.DIGEST}}
        with patch.object(index, "urlopen") as response:
            response.return_value.__enter__.return_value.read.return_value = b"changed"
            with self.assertRaisesRegex(ValueError, "Downloaded distribution"):
                index.download(item, sdk.DIGEST)
        with self.assertRaises(ValueError):
            w.verify_bundle(w.PACKAGE, {"sha256": sdk.DIGEST}, b"changed", "commit")

    def test_sdk_fallback_only_if_unavailable(self):
        dest = MagicMock()
        with patch("subprocess.run") as gh, patch.object(index, "release", return_value={sdk.WHEEL: {}}), \
                patch.object(index, "download", return_value=b"wheel") as download:
            gh.return_value.returncode = 1
            sdk.fetch(dest)
            download.assert_called_once_with({}, sdk.DIGEST)
            gh.return_value.returncode = 0
            with self.assertRaises(ValueError):
                sdk.fetch(dest)
            self.assertEqual(download.call_count, 1)


if __name__ == "__main__":
    unittest.main()
