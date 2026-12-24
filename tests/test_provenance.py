import unittest

from helpers import TmpCase, sha

from slk.manifest import Manifest
from slk.provenance import check_provenance

A = b"import b\nprint(b.f())\n"
B = b"def f():\n    return 2\n"


class Provenance(TmpCase):
    def setUp(self):
        super().setUp()
        self.write("a.py", A)
        self.write("b.py", B)

    def run_check(self, m=None):
        return self.rules(check_provenance(self.root, m or Manifest(), repo=None))

    def test_map_matches(self):
        self.write("out.json", {"code_sha256": {"a.py": sha(A), "b.py": sha(B)}, "environment": {}})
        self.assertEqual(self.run_check(), [])

    def test_stale_sibling_module(self):
        # The incident: an imported module was edited after the output was made.
        self.write("out.json", {"code_sha256": {"a.py": sha(A), "b.py": sha(b"old\n")}, "environment": {}})
        self.assertEqual(self.run_check(), ["PV1"])

    def test_single_hash(self):
        self.write("out.json", {"code_sha256": sha(A), "env": {}})
        self.assertEqual(self.run_check(), [])
        self.write("out.json", {"code_sha256": sha(b"gone\n"), "env": {}})
        self.assertEqual(self.run_check(), ["PV2"])

    def test_nested_file_hash_pairs(self):
        self.write("inputs/x.txt", "data\n")
        good = {"provenance": {"code_sha256": sha(A), "environment": {}},
                "input": {"file": "inputs/x.txt", "sha256": sha(b"data\n")}}
        self.write("out.json", good)
        self.assertEqual(self.run_check(), [])
        good["input"]["sha256"] = sha(b"other\n")
        self.write("out.json", good)
        self.assertEqual(self.run_check(), ["PV1"])

    def test_missing_file_is_a_note(self):
        self.write("out.json", {"code_sha256": sha(A), "environment": {},
                                "inputs_sha256": {"elsewhere.json": sha(b"z")}})
        self.assertEqual(self.run_check(), ["PV3"])

    def test_required_keys(self):
        self.write("out.json", {"code_sha256": sha(A)})
        self.assertEqual(self.run_check(), ["PV4"])

    def test_dotted_required_key_is_a_path(self):
        self.write("out.json", {"code_sha256": sha(A), "environment": {}, "provenance": {"started": "x"}})
        self.assertEqual(self.run_check(Manifest(required=["provenance.started"])), [])
        self.assertEqual(self.run_check(Manifest(required=["provenance.missing"])), ["PV4"])
        self.assertEqual(self.run_check(Manifest(required=["started"])), [])         # plain: anywhere
        self.assertEqual(self.run_check(Manifest(required=["other.started"])), ["PV4"])  # dotted: only that path

    def test_plain_json_ignored(self):
        self.write("inputs.json", {"V1": 0.16, "r1": -2.7})
        self.assertEqual(self.run_check(), [])

    def test_explicit_outputs_held_at_any_depth(self):
        # Issue 3: a JSON in a subfolder with no hash or environment was taken for an input, though slk.toml
        # names outputs = ["*.json"]. Once outputs are set, every match is held to the required keys.
        self.write("second-check/check.json", {"agrees": True, "value": 1.5})
        self.assertEqual(self.run_check(), [])  # default: looks like an input, skipped
        m = Manifest(outputs=["*.json"], outputs_explicit=True)
        fs = check_provenance(self.root, m, repo=None)
        self.assertEqual([(f.rule, f.file) for f in fs], [("PV4", "second-check/check.json")] * 2)

    def test_explicit_outputs_from_toml(self):
        from slk.manifest import load
        self.write("slk.toml", '[provenance]\noutputs = ["results/*.json"]\n')
        self.write("results/deep/r.json", {"x": 1})
        self.write("inputs.json", {"x": 1})
        m = load(self.root)
        self.assertTrue(m.outputs_explicit)
        fs = check_provenance(self.root, m, repo=None)
        self.assertEqual({f.file for f in fs}, {"results/deep/r.json"})

    def test_unparseable(self):
        self.write("out.json", "{not json")
        self.assertEqual(self.run_check(), ["PV6"])

    def test_flat_python_and_platform_count_as_environment(self):
        self.write("out.json", {"provenance": {"code_sha256": sha(A), "python": "3.14", "platform": "Linux"}})
        self.assertEqual(self.run_check(), [])

    def test_upstream_commit_not_checked(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write("out.json", {"code_sha256": sha(A), "environment": {},
                                "input": {"url": "https://example.org/x", "commit": "a" * 40},
                                "code_commit": "b" * 40})
        rules = self.rules(check_provenance(self.root, Manifest(), repo=self.root))
        self.assertEqual(rules, ["PV5"])  # only our own code_commit is checked


if __name__ == "__main__":
    unittest.main()
