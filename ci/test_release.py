import hashlib
import json
import os
import unittest
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import release as r


class ReleaseFixture(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.sha = "a" * 40
        self.a = dict(operation="rollout", commit=self.sha, run_id="7", region=r.REGION,
                      account="123456789012", name="cloudpixels-demo", owner_approved=True,
                      user_approved=True, eligible=True, no_upgrade=True, zero_personal_cost=True,
                      cleanup_and_risks_reviewed=True, estimated_usd="1", max_total_usd="2",
                      expires=(self.now + timedelta(minutes=30)).isoformat(),
                      cleanup_by=(self.now + timedelta(days=1)).isoformat(),
                      credits_expire=(self.now + timedelta(days=2)).isoformat(),
                      image_commit=self.sha, digest="sha256:" + "b" * 64,
                      version="v1", plan_sha256=hashlib.sha256(b"reviewed").hexdigest())
        env = patch.dict(os.environ, GITHUB_RUN_ID="7", GITHUB_SHA=self.sha, OP="rollout",
                         GITHUB_REPOSITORY=r.REPO, GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1")
        env.start()
        self.addCleanup(env.stop)
        self.name = self.a["name"] + "-worker"
        self.image = r.repository(self.a) + "@" + self.a["digest"]
        old = dict(family=self.name, container_definitions=json.dumps([dict(name="worker", image="old")]))
        new = dict(old, container_definitions=json.dumps([dict(name="worker", image=self.image)]))
        service = dict(name=self.name, cluster="arn:aws:ecs:ap-south-1:123456789012:cluster/" + self.name)
        self.task = dict(actions=["create", "delete"], before=old, after=new, after_unknown={})
        self.service = dict(actions=["update"], before=service, after=service.copy(),
                            after_unknown={"task_definition": True})
        self.plan = dict(terraform_version="1.15.8", complete=True, applyable=True,
                         variables={"approved_account": {"value": self.a["account"]},
                                    "name": {"value": self.a["name"]},
                                    "release": {"value": {"digest": self.a["digest"]}}},
                         resource_changes=[
                             dict(address="aws_ecs_task_definition.worker[0]", change=self.task),
                             dict(address="aws_ecs_service.worker[0]", change=self.service)])
        self.run = dict(id=42, event="push", head_repository={"full_name": r.REPO},
                        head_branch="main", head_sha=self.sha, conclusion="success",
                        path=".github/workflows/checks.yml", run_attempt=1)
        self.jobs = [dict(name=name, conclusion="success", head_sha=self.sha)
                     for name in ("worker", "app", "source", "terraform", "frontend")]


class Gates(ReleaseFixture):
    @patch("release.github")
    def test_automatic_source(self, get):
        get.return_value = dict(total_count=5, jobs=self.jobs)
        event = dict(action="completed", workflow_run=self.run)
        r.source("workflow_run", event, "publish", self.sha)
        get.assert_called_once_with("actions/runs/42/attempts/1/jobs?per_page=100")
        for key, value in dict(event="pull_request", head_repository={"full_name": "fork/repo"},
                               head_branch="other", head_sha="b"*40, conclusion="failure",
                               path=".github/workflows/other.yml", run_attempt=2).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.source("workflow_run", dict(event, workflow_run=dict(self.run, **{key: value})),
                         "publish", self.sha)
        with self.assertRaises(ValueError):
            r.source("workflow_run", event, "rollback", self.sha)
        with self.assertRaises(ValueError):
            r.source("pull_request", event, "publish", self.sha)
        self.assertEqual(get.call_count, 1)

    @patch("release.github")
    def test_incomplete_or_untrusted_checks(self, get):
        event = dict(action="completed", workflow_run=self.run)
        for changes in (dict(conclusion="skipped"), dict(conclusion="failure"),
                        dict(name="app"), dict(head_sha="c"*40)):
            get.return_value = dict(total_count=5, jobs=[dict(self.jobs[0], **changes), *self.jobs[1:]])
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                r.source("workflow_run", event, "publish", self.sha)
        get.return_value = dict(total_count=6, jobs=self.jobs)
        with self.assertRaises(ValueError):
            r.source("workflow_run", event, "publish", self.sha)

    def test_manual_scope(self):
        event = {"inputs": {"operation": "rollback"}}
        r.source("workflow_dispatch", event, "rollback", self.sha)
        with self.assertRaises(ValueError):
            r.source("workflow_dispatch", event, "publish", self.sha)

    @patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_run")
    def test_automatic_rollout_digest(self):
        for published in ("", "sha256:" + "a"*64):
            with patch.dict(os.environ, PUBLISHED_DIGEST=published), self.assertRaises(ValueError):
                r.approve(self.a, "rollout", self.sha, self.now)
        with patch.dict(os.environ, PUBLISHED_DIGEST=self.a["digest"]):
            r.approve(self.a, "rollout", self.sha, self.now)

    @patch("release.github")
    @patch("release.publish")
    @patch("release.deploy")
    def test_chain(self, deploy, publish, get):
        get.return_value = dict(total_count=5, jobs=self.jobs)
        publish.return_value = self.a["digest"]
        deploy.return_value = (3, 0)
        with TemporaryDirectory() as folder, patch.object(r.sys, "argv", ["release.py", "execute"]):
            event, output = Path(folder) / "event", Path(folder) / "out"
            event.write_text(json.dumps(dict(action="completed", workflow_run=self.run)))
            report = Path(folder) / "summary"
            with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_run", GITHUB_EVENT_PATH=str(event),
                            GITHUB_STEP_SUMMARY=str(report),
                            GITHUB_OUTPUT=str(output), AWS_REGION=r.REGION, OP="publish",
                            APPROVAL=json.dumps(dict(self.a, operation="publish"))):
                r.main()
                publish.assert_called_once()
                deploy.assert_not_called()
                self.assertEqual(output.read_text(), "digest=" + self.a["digest"] + "\n")
                os.environ.update(OP="rollout", APPROVAL=json.dumps(self.a),
                                  PUBLISHED_DIGEST=output.read_text().strip().split("=")[1])
                r.main()
                deploy.assert_called_once_with(self.a)
                text = report.read_text()
                self.assertIn("Stable ECS revision 3", text)
                self.assertIn("Idle service", text)
                self.assertEqual(text.count(self.a["digest"]), 2)
                for key in ("account", "name", "plan_sha256"):
                    self.assertNotIn(self.a[key], text)

    def test_approval(self):
        r.approve(self.a, "rollout", self.sha, self.now)
        for key, value in dict(user_approved="true", owner_approved=False, eligible=False,
                               zero_personal_cost=1, expires=self.now.isoformat(), run_id="8",
                               account="root", version="null", region="us-east-1", max_total_usd="0",
                               image_commit="c"*40, plan_sha256="bad", commit="d"*40).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.approve(dict(self.a, **{key: value}), "rollout", self.sha, self.now)

    def test_rollback(self):
        a = dict(self.a, operation="rollback", image_commit="d"*40, previously_verified=False)
        with self.assertRaises(ValueError):
            r.approve(a, "rollback", self.sha, self.now)
        r.approve(dict(a, previously_verified=True), "rollback", self.sha, self.now)

    @patch("release.github")
    def test_protected_main(self, get):
        branch = dict(protected=True, commit=dict(sha=self.sha))
        rule = dict(type="required_reviewers", prevent_self_review=True, reviewers=["reviewer"])
        env = dict(can_admins_bypass=False, protection_rules=[rule],
                   deployment_branch_policy=dict(custom_branch_policies=True))
        policies = dict(total_count=1, branch_policies=[dict(name="main", type="branch")])
        get.side_effect = [branch, env, policies]
        r.protected("publish", self.sha)
        for responses in ([dict(branch, protected=False)], [branch, env, dict(policies, total_count=2)],
                          [branch, dict(env, protection_rules=[])], [dict(branch, commit=dict(sha="other"))]):
            get.side_effect = responses
            with self.assertRaises(ValueError):
                r.protected("publish", self.sha)

    @patch("release.github")
    def test_administrator_bypass(self, get):
        for op in ("publish", "rollout", "rollback"):
            for settings in ({}, {"can_admins_bypass": True}):
                get.return_value = settings
                with self.subTest(op=op, settings=settings), self.assertRaises(ValueError):
                    r.environment(op)

    def test_reject_tag_removal(self):
        for change in (self.service, self.task):
            change["before"]["tags_all"] = {"preexisting": "keep"}
            with self.assertRaises(ValueError):
                r.review(self.plan, self.a)
            del change["before"]["tags_all"]

    @patch("release.protected")
    @patch("release.aws")
    def test_live(self, aws, protected):
        identity = dict(Account=self.a["account"], Arn="arn:aws:sts::123456789012:assumed-role/cloudpixels-demo-deployer/cp-7")
        plan = dict(accountId=self.a["account"], accountPlanType="FREE", accountPlanStatus="ACTIVE",
                    accountPlanRemainingCredits=dict(unit="USD", amount=3),
                    accountPlanExpirationDate=self.a["credits_expire"])
        aws.side_effect = [identity, plan]
        r.live(self.a)
        for replies in ([dict(identity, Arn="root")], [identity, dict(plan, accountPlanType="PAID")],
                        [identity, dict(plan, accountPlanRemainingCredits=dict(unit="USD", amount=1))]):
            aws.side_effect = replies
            with self.assertRaises(ValueError):
                r.live(self.a)

    def test_only_image_changes(self):
        self.service["after_unknown"]["network_configuration"] = [{"subnets": [False, False]}]
        r.review(self.plan, self.a)
        self.service["after_unknown"]["network_configuration"] = [{"subnets": [True]}]
        with self.assertRaises(ValueError):
            r.review(self.plan, self.a)
        del self.service["after_unknown"]["network_configuration"]
        with self.assertRaises(ValueError):
            r.review(dict(self.plan, resource_drift=[{}]), self.a)
        with self.assertRaises(ValueError):
            r.review(self.plan, dict(self.a, digest="wrong"))
        for change, field in [(self.task, "task_role_arn"), (self.service, "desired_count")]:
            change["after"][field] = "unexpected"
            with self.assertRaises(ValueError):
                r.review(self.plan, self.a)
            del change["after"][field]
        self.plan["resource_changes"].append(dict(address="other", change=dict(actions=["delete"])))
        with self.assertRaises(ValueError):
            r.review(self.plan, self.a)

    @patch("release.live")
    @patch("release.digest")
    @patch("release.command")
    @patch("release.aws")
    def test_saved_plan_only(self, aws, command, digest, live):
        digest.return_value = self.a["digest"]
        def run(*args):
            if "get-object" in args:
                Path(args[-1]).write_bytes(b"reviewed")
            if "show" in args:
                return json.dumps(self.plan)
        command.side_effect = run
        aws.side_effect = [dict(services=[dict(taskDefinition="worker:2", runningCount=0,
                                               desiredCount=0, pendingCount=0)]),
                           dict(taskDefinition=dict(family=self.name, revision=2,
                                                    containerDefinitions=[dict(image=self.image)])),
                           dict(taskArns=[])]
        with self.assertRaises(ValueError):
            r.deploy(dict(self.a, plan_sha256="0"*64))
        self.assertEqual(command.call_count, 1)
        with patch("builtins.print") as output:
            r.deploy(self.a)
            output.assert_any_call("Zero tasks. Only the service configuration was verified.")
        applied, = [c.args for c in command.call_args_list if "apply" in c.args]
        self.assertTrue(applied[-1].endswith("release.tfplan"))
        self.assertEqual(live.call_count, 3)

    @patch("release.aws")
    def test_running_workers(self, aws):
        service = dict(taskDefinition="worker:2", runningCount=2, desiredCount=2, pendingCount=0)
        worker = dict(name="worker", lastStatus="RUNNING", imageDigest=self.a["digest"])
        first = dict(taskArn="one", taskDefinitionArn="worker:2", lastStatus="RUNNING", containers=[worker])
        second = dict(first, taskArn="two")
        listing = dict(taskArns=["one", "two"])
        aws.side_effect = [listing, dict(failures=[], tasks=[first, second])]
        with patch("builtins.print") as output:
            r.verify_tasks(self.a, service)
            output.assert_called_once_with("Verified running worker count", 2, "at digest", self.a["digest"])
        for bad in (dict(second, taskDefinitionArn="worker:1"), dict(second, lastStatus="STOPPED"),
                    dict(second, containers=[dict(worker, imageDigest="unexpected")]), first):
            aws.side_effect = [listing, dict(failures=[], tasks=[first, bad])]
            with self.assertRaises(ValueError):
                r.verify_tasks(self.a, service)
        for replies in ([dict(taskArns=["one"])], [listing, dict(failures=["missing"], tasks=[first])]):
            aws.side_effect = replies
            with self.assertRaises(ValueError):
                r.verify_tasks(self.a, service)

    @patch("release.aws")
    def test_manifest_must_be_single_platform(self, aws):
        image = dict(imageId=dict(imageDigest=self.a["digest"]),
                     imageManifestMediaType="application/vnd.oci.image.index.v1+json")
        aws.return_value = dict(failures=[], images=[image])
        with self.assertRaises(ValueError):
            r.digest(self.a, self.sha)
        image["imageManifestMediaType"] = "application/vnd.oci.image.manifest.v1+json"
        self.assertEqual(r.digest(self.a, self.sha), self.a["digest"])

    @patch("release.live")
    @patch("release.digest", return_value="sha256:" + "1"*64)
    @patch("release.command", return_value=b"digest: sha256:" + b"2"*64)
    def test_publish_mismatch(self, command, digest, live):
        with self.assertRaises(ValueError):
            r.publish(dict(self.a, operation="publish"))
