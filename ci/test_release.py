import hashlib
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import release as r


class Gates(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.sha = "a" * 40
        self.a = dict(operation="rollout", commit=self.sha, approval_id="c" * 64, region=r.REGION,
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

    def test_approval(self):
        r.approve(self.a, "rollout", self.sha, self.now)
        for key, value in dict(user_approved="true", owner_approved=False, no_upgrade=False,
                               cleanup_and_risks_reviewed=False, expires=self.now.isoformat(), approval_id="bad",
                               account="root", version="null", region="us-east-1", max_total_usd="0",
                               image_commit="c"*40, plan_sha256="bad", commit="d"*40).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.approve(dict(self.a, **{key: value}), "rollout", self.sha, self.now)

    @patch("release.command")
    def test_consumed_approval_cannot_replay(self, command):
        seen = set()
        def atomic(*args, **kwargs):
            key = args[args.index('--key') + 1]
            if key in seen:
                raise RuntimeError('precondition failed')
            seen.add(key)
            self.assertIn('--if-none-match', args)
            self.assertEqual(args[args.index('--if-none-match') + 1], '*')
        command.side_effect = atomic
        r.consume(self.a)
        with self.assertRaises(RuntimeError):
            r.consume(self.a)
        self.assertEqual(len(seen), 1)

    def test_rollback(self):
        a = dict(self.a, operation="rollback", image_commit="d"*40, previously_verified=False)
        with self.assertRaises(ValueError):
            r.approve(a, "rollback", self.sha, self.now)
        r.approve(dict(a, previously_verified=True), "rollback", self.sha, self.now)

    @patch("release.github")
    def test_protected_main(self, get):
        branch = dict(protected=True, commit=dict(sha=self.sha))
        rule = dict(type="required_reviewers", prevent_self_review=True, reviewers=["reviewer"])
        env = dict(protection_rules=[], deployment_branch_policy=dict(custom_branch_policies=True))
        policies = dict(total_count=1, branch_policies=[dict(name="main", type="branch")])
        get.side_effect = [branch, env, policies]
        r.protected("publish", self.sha)
        get.side_effect = [dict(branch, protected=False), env, policies]
        r.protected("publish", self.sha)
        with patch.dict(os.environ, {"GITHUB_REF": "refs/heads/other"}):
            with self.assertRaises(ValueError):
                r.protected("publish", self.sha)
        for responses in ([branch, env, dict(policies, total_count=2)],
                          [branch, dict(env, protection_rules=[rule])], [dict(branch, commit=dict(sha="other"))]):
            get.side_effect = responses
            with self.assertRaises(ValueError):
                r.protected("publish", self.sha)

    def test_release_requires_checks_before_release(self):
        workflow = Path('.github/workflows/release.yml').read_text()
        self.assertIn('needs: checks', workflow)
        self.assertIn('uses: ./.github/workflows/checks.yml', workflow)
        self.assertNotIn('always()', workflow)

    @patch("release.protected")
    @patch("release.aws")
    def test_live(self, aws, protected):
        identity = dict(Account=self.a["account"], Arn="arn:aws:sts::123456789012:assumed-role/cloudpixels-demo-deployer/cp-7")
        aws.return_value = identity
        r.live(self.a)
        aws.return_value = dict(identity, Arn="root")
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
