"""Offline CD rehearsal. Run from the repository root with python ci/test_rehearsal.py."""

import hashlib
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import release as r
from test_release import ReleaseFixture


class Rehearsal(ReleaseFixture):
    """Exercise production entry points with synthetic external responses only."""

    def setUp(self):
        super().setUp()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.output = self.folder / "outputs"
        self.event = self.folder / "event"
        self.report = self.folder / "summary"
        self.previous = "sha256:" + "c" * 64
        self.previous_commit = "d" * 40
        self.current = self.previous
        self.revision = 1
        self.images = {"git-" + self.previous_commit: self.previous}
        self.applied = []
        self.running_override = None
        self.enterContext(patch.dict(os.environ, GITHUB_OUTPUT=str(self.output),
                                     GITHUB_EVENT_PATH=str(self.event), AWS_REGION=r.REGION,
                                     GITHUB_STEP_SUMMARY=str(self.report), PUBLISHED_DIGEST=""))
        self.enterContext(patch.object(r, "github", side_effect=self.github))
        self.enterContext(patch.object(r, "command", side_effect=self.command))
        self.enterContext(patch.object(r, "aws", side_effect=self.aws))
        self.enterContext(patch.object(r.subprocess, "run", side_effect=AssertionError("No processes")))
        self.enterContext(patch.object(r.urllib.request, "urlopen", side_effect=AssertionError("No network")))

    def github(self, path):
        if path == "actions/runs/42/attempts/1/jobs?per_page=100":
            return dict(total_count=5, jobs=self.jobs)
        if path == "branches/main":
            return dict(protected=True, commit=dict(sha=self.sha))
        self.assertIn(path.split("/")[1], ("cloudpixels-publish", "cloudpixels-deploy"))
        if path.endswith("/deployment-branch-policies"):
            return dict(total_count=1, branch_policies=[dict(name="main", type="branch")])
        return dict(can_admins_bypass=False, deployment_branch_policy=dict(custom_branch_policies=True),
                    protection_rules=[dict(type="required_reviewers", prevent_self_review=True,
                                           reviewers=["synthetic-reviewer"])])

    def aws(self, service, operation, *args):
        if service == "sts" and operation == "get-caller-identity":
            role = "publisher" if self.op == "publish" else "deployer"
            arn = f"arn:aws:sts::{self.a['account']}:assumed-role/{self.a['name']}-{role}/cp-{self.run_id}"
            return dict(Account=self.a["account"], Arn=arn)
        if service == "freetier" and operation == "get-account-plan-state":
            return dict(accountId=self.a["account"], accountPlanType="FREE", accountPlanStatus="ACTIVE",
                        accountPlanRemainingCredits=dict(unit="USD", amount=3),
                        accountPlanExpirationDate=self.a["credits_expire"])
        if service == "ecr" and operation == "batch-get-image":
            tag = args[args.index("--image-ids") + 1].removeprefix("imageTag=")
            return dict(failures=[], images=[dict(imageId=dict(imageDigest=self.images[tag]),
                                                   imageManifestMediaType="application/vnd.oci.image.manifest.v1+json")])
        self.assertEqual(service, "ecs")
        revision = f"{self.name}:{self.revision}"
        if operation == "describe-services":
            return dict(services=[dict(taskDefinition=revision, runningCount=1, desiredCount=1, pendingCount=0)])
        if operation == "describe-task-definition":
            self.assertEqual(args[-1], revision)
            return dict(taskDefinition=dict(family=self.name, revision=self.revision,
                        containerDefinitions=[dict(image=r.repository(self.a) + "@" + self.current)]))
        if operation == "list-tasks":
            return dict(taskArns=["synthetic-task"])
        self.assertEqual(operation, "describe-tasks")
        worker = dict(name="worker", lastStatus="RUNNING", imageDigest=self.running_override or self.current)
        return dict(failures=[], tasks=[dict(taskArn="synthetic-task", lastStatus="RUNNING",
                                            taskDefinitionArn=revision, containers=[worker])])

    def command(self, *args, stdin=None):
        if args[0] == "docker":
            if "push" in args:
                tag = "git-" + self.sha
                self.assertEqual(args[-1], r.repository(self.a) + ":" + tag)
                self.assertNotIn(tag, self.images)
                self.images[tag] = self.a["digest"]
                return ("digest: " + self.a["digest"]).encode()
            self.assertTrue("tag" in args or "login" in args)
            return b""
        if args[:3] == ("aws", "ecr", "get-login-password"):
            return b""
        if args[:3] == ("aws", "s3api", "get-object"):
            self.assertEqual(args[args.index("--version-id") + 1], self.approval["version"])
            self.saved = Path(args[-1])
            self.saved.write_bytes(self.plan_bytes)
            return b""
        if args[:3] == ("aws", "ecs", "wait"):
            return b""
        self.assertEqual(list(args[:2]), r.TF)
        if args[2] == "init":
            return b""
        self.assertEqual(Path(args[-1]), self.saved)
        if args[2] == "show":
            return self.saved.read_bytes()
        self.assertEqual(args[2], "apply")
        self.assertEqual(self.saved.read_bytes(), self.plan_bytes)
        self.current = self.plan["variables"]["release"]["value"]["digest"]
        self.applied.append(self.current)
        self.revision += 1
        return b""

    def run_operation(self, operation, *, verified=True, corrupt=False):
        self.op = operation
        rollback = operation == "rollback"
        self.run_id = "8" if rollback else "7"
        target = self.previous if rollback else self.a["digest"]
        for field, digest in [("before", self.current), ("after", target)]:
            self.task[field]["container_definitions"] = json.dumps([
                dict(name="worker", image=r.repository(self.a) + "@" + digest)])
        self.plan["variables"]["release"]["value"]["digest"] = target
        self.plan_bytes = json.dumps(self.plan).encode()
        self.approval = dict(self.a, operation=operation, run_id=self.run_id, digest=target,
                             image_commit=self.previous_commit if rollback else self.sha,
                             previously_verified=verified, version="v2" if rollback else "v1",
                             plan_sha256=hashlib.sha256(self.plan_bytes).hexdigest())
        if corrupt:
            self.plan_bytes += b" "
        payload = (dict(inputs=dict(operation="rollback")) if rollback
                   else dict(action="completed", workflow_run=self.run))
        self.event.write_text(json.dumps(payload))
        os.environ.update(OP=operation, APPROVAL=json.dumps(self.approval), GITHUB_RUN_ID=self.run_id,
                          GITHUB_EVENT_NAME="workflow_dispatch" if rollback else "workflow_run")
        self.output.write_text("")
        with redirect_stdout(io.StringIO()):
            for stage in ("preflight", "role", "execute"):
                with patch.object(r.sys, "argv", ["release.py", stage]):
                    r.main()
        lines = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        role = "publisher" if operation == "publish" else "deployer"
        self.assertTrue(lines["role"].endswith(f"/{self.a['name']}-{role}"))
        if operation == "publish":
            os.environ["PUBLISHED_DIGEST"] = lines["digest"]
        if __name__ == "__main__":
            image = "A" if self.current == self.previous else "B"
            print(f"  [simulation] {operation:8} | service revision {self.revision} | image {image}",
                  file=r.sys.stderr)

    def test_publish_rollout_rollback(self):
        """Publish B, promote B at revision 2, then restore A at revision 3."""
        self.run_operation("publish")
        self.assertEqual(self.current, self.previous)
        self.run_operation("rollout")
        self.assertEqual(self.current, self.a["digest"])
        self.run_operation("rollback")
        self.assertEqual(self.applied, [self.a["digest"], self.previous])
        self.assertEqual(self.revision, 3)
        summary = self.report.read_text()
        self.assertIn("Worker rollback", summary)
        self.assertIn("Stable ECS revision 3", summary)
        self.assertNotIn(self.a["account"], summary)
        self.assertNotIn(self.a["name"], summary)

    def test_refuse_unverified_rollback(self):
        """An unverified rollback cannot replace the running release."""
        self.run_operation("publish")
        self.run_operation("rollout")
        with self.assertRaises(ValueError):
            self.run_operation("rollback", verified=False)
        self.assertEqual(self.applied, [self.a["digest"]])

    def test_stop_on_changed_plan(self):
        """A changed plan stops before apply and preserves the original image."""
        self.run_operation("publish")
        with self.assertRaises(ValueError):
            self.run_operation("rollout", corrupt=True)
        self.assertEqual(self.applied, [])
        self.assertEqual(self.current, self.previous)

    def test_wrong_running_digest(self):
        """A stale worker after apply blocks confirmation and requires investigation."""
        self.run_operation("publish")
        self.running_override = self.previous
        with self.assertRaises(ValueError):
            self.run_operation("rollout")
        self.assertEqual(self.applied, [self.a["digest"]])
        self.assertNotIn("Stable ECS revision", self.report.read_text())


if __name__ == "__main__":
    print("CloudPixels | OFFLINE SIMULATION ONLY | No AWS or GitHub deployment", flush=True)
    unittest.main(verbosity=2)
