import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

# The tests never read the real user config (your own scan patterns); tests that need one set SLK_CONFIG.
os.environ["SLK_CONFIG"] = ""


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class TmpCase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def write(self, rel: str, content, folder: Path | None = None) -> Path:
        p = (folder or self.root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, (dict, list)):
            content = json.dumps(content, indent=2)
        if isinstance(content, str):
            content = content.encode("utf-8")
        p.write_bytes(content)
        return p

    @staticmethod
    def rules(findings) -> list[str]:
        return sorted(f.rule for f in findings)
