import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "methodist_pipeline.py"
TEMPLATE = ROOT / "docs" / "pipeline-record.example.json"


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.repo = Path(work.name)
        cls.git("init", "-q")
        cls.git("config", "user.name", "Pipeline Tests")
        cls.git("config", "user.email", "tests@example.invalid")
        cls.git("commit", "--allow-empty", "-qm", "Base")
        cls.base = cls.git("rev-parse", "HEAD")
        cls.git("commit", "--allow-empty", "-qm", "Candidate")
        cls.candidate = cls.git("rev-parse", "HEAD")
        cls.git("commit", "--allow-empty", "-qm", "Updated candidate")
        cls.updated = cls.git("rev-parse", "HEAD")

    @classmethod
    def git(cls, *args):
        return subprocess.check_output(["git", "-C", str(cls.repo), *args], text=True).strip()

    def setUp(self):
        self.record = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.scope = {"order_id": "T-1", "revision": "approved-v2", "base_sha": self.base}

    def fill_order(self):
        self.record["order"].update(
            id="T-1", revision="approved-v2", base_sha=self.base, author="specifier",
            scenario_approval_ref="agreement",
        )
        self.record["order_review"].update(
            **self.scope, reviewer="order-reviewer", independent=True, result="GO", ref="review",
        )
        self.fill_accounting("accounting_open", self.scope)

    def fill_accounting(self, key, version):
        fields = self.record[key]
        fields.update(**version, coordinator="BCSP")
        for point in fields["points"]:
            fields["points"][point] = f"{key}/{point}"

    def fill_candidate(self):
        self.fill_order()
        self.record["candidate"].update(sha=self.candidate, pr="PR #42", developer="developer")
        version = {"order_id": "T-1", "revision": "approved-v2", "sha": self.candidate}
        self.record["tests"].update(**version, result="PASS", ref="test log")
        self.record["code_review"].update(
            **version, reviewer="code-reviewer", independent=True, result="GO", ref="review log",
        )
        return {**version, "deployment_id": "fornex-artifact-42"}

    def fill_fornex(self):
        version = self.fill_candidate()
        self.record["deployment"].update(**version, owner="owner", ref="deployment log")
        self.record["fornex"].update(
            **version, tester="tester", result="PASS", ref="browser run", observed_version_ref="version badge",
        )
        return version

    def check(self, stage, code=1, env=None, repo=None, **overrides):
        args = {"order_id": "T-1", "order_revision": "approved-v2", "base_sha": self.base, **overrides}
        with tempfile.TemporaryDirectory() as directory:
            record = Path(directory) / "record.json"
            record.write_text(json.dumps(self.record), encoding="utf-8")
            command = [sys.executable, "-I", str(SCRIPT), str(record), "--repo", str(repo or self.repo)]
            for name, argument in args.items():
                if argument is not None:
                    command.extend(["--" + name.replace("_", "-"), argument])
            result = subprocess.run(command, env=env, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        output = result.stderr if code == 2 else result.stdout
        self.assertTrue(output.startswith(stage + ":"), output)

    def test_approval_and_review_precede_development(self):
        self.check("ORDER_NOT_READY")
        self.fill_order()
        self.record["order_review"]["reviewer"] = "SPECIFIER"
        self.check("ORDER_REVIEW_REQUIRED")
        self.record["order_review"]["reviewer"] = "order-reviewer"
        self.record["order_review"]["revision"] = "old"
        self.check("ORDER_REVIEW_REQUIRED")

    def test_current_order_id_revision_and_base_required(self):
        self.fill_order()
        self.check("STALE_ORDER", order_id="T-2")
        self.check("STALE_ORDER", order_revision="old")
        self.check("STALE_ORDER", base_sha=self.candidate)

    def test_accounting_open_allows_development(self):
        self.fill_order()
        self.check("READY_FOR_DEVELOPMENT")
        self.record["accounting_open"]["points"]["journal"] = ""
        self.check("ACCOUNTING_OPEN_REQUIRED")

    def test_current_candidate_requires_fresh_tests_and_review(self):
        self.fill_candidate()
        self.check("STALE_CANDIDATE")
        self.check("STALE_CANDIDATE", candidate_sha=self.updated)
        self.record["tests"]["revision"] = "old"
        self.check("TESTS_REQUIRED", candidate_sha=self.candidate)
        self.record["tests"]["revision"] = "approved-v2"
        self.record["code_review"]["sha"] = self.updated
        self.check("CODE_REVIEW_REQUIRED", candidate_sha=self.candidate)
        self.record["code_review"]["sha"] = self.candidate
        self.record["code_review"]["reviewer"] = "developer"
        self.check("CODE_REVIEW_REQUIRED", candidate_sha=self.candidate)
        self.record["code_review"]["reviewer"] = "code-reviewer"
        self.check("READY_FOR_FORNEX", candidate_sha=self.candidate)

    def test_fornex_requires_evidence_of_observed_version(self):
        self.fill_fornex()
        self.record["deployment"]["sha"] = self.updated
        self.check("READY_FOR_FORNEX", candidate_sha=self.candidate)
        self.record["deployment"]["sha"] = self.candidate
        self.record["fornex"]["deployment_id"] = "replaced-build"
        self.check("FORNEX_CHECK_REQUIRED", candidate_sha=self.candidate)
        self.record["fornex"]["deployment_id"] = self.record["deployment"]["deployment_id"]
        self.record["fornex"]["observed_version_ref"] = ""
        self.check("FORNEX_CHECK_REQUIRED", candidate_sha=self.candidate)
        self.record["fornex"]["observed_version_ref"] = "observed version badge"
        self.check("READY_FOR_ACCEPTANCE", candidate_sha=self.candidate)

    def test_close_requires_acceptance_and_all_points_for_same_version(self):
        version = self.fill_fornex()
        self.record["acceptance"].update(**version, result="ACCEPTED", ref="decision")
        self.record["acceptance"]["deployment_id"] = "earlier-artifact"
        self.check("READY_FOR_ACCEPTANCE", candidate_sha=self.candidate)
        self.record["acceptance"]["deployment_id"] = version["deployment_id"]
        self.check("ACCOUNTING_CLOSE_REQUIRED", candidate_sha=self.candidate)
        self.fill_accounting("accounting_close", version)
        self.record["accounting_close"]["points"]["canon"] = ""
        self.check("ACCOUNTING_CLOSE_REQUIRED", candidate_sha=self.candidate)
        self.record["accounting_close"]["points"]["canon"] = "accepted order canon"
        self.check("COMPLETE", code=0, candidate_sha=self.candidate)

    def test_invalid_candidate_and_malformed_record(self):
        self.fill_candidate()
        self.record["candidate"]["sha"] = self.base
        self.check("INVALID_CANDIDATE", candidate_sha=self.base)
        self.record["order"] = []
        self.check("ERROR", code=2)

    def test_inherited_git_dir_does_not_redirect_checks(self):
        self.fill_order()
        env = {**os.environ, "GIT_DIR": str(self.repo / "wrong.git")}
        self.check("READY_FOR_DEVELOPMENT", env=env)

    def test_missing_object_is_not_fetched_from_promisor(self):
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["git", "init", "-q", directory], check=True)
            for key, setting in (
                ("core.repositoryformatversion", "1"),
                ("extensions.partialClone", "origin"),
                ("remote.origin.url", self.repo.resolve().as_uri()),
                ("remote.origin.promisor", "true"),
            ):
                subprocess.run(["git", "-C", directory, "config", key, setting], check=True)
            self.check("ERROR", code=2, repo=directory)
            packs = Path(directory) / ".git" / "objects" / "pack"
            self.assertEqual(list(packs.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
