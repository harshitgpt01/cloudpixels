"""Private release checks. Never forward command output or exceptions to public logs."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

REGION = "ap-south-1"
REPO = "harshitgpt01/cloudpixels"
TF = ["terraform", "-chdir=infra/pipeline"]


def require(ok):
    if not ok:
        raise ValueError("release gate failed")


def command(*args, stdin=None):
    env = {k: v for k, v in os.environ.items() if k not in ("APPROVAL", "GH_TOKEN")}
    return subprocess.run(args, input=stdin, capture_output=True, check=True, env=env).stdout


def aws(*args):
    return json.loads(command("aws", *args, "--output", "json", "--no-cli-pager"))


def github(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}",
                                 headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)


def source(event, payload, op, sha):
    """A completed workflow alone is insufficient evidence for a release."""
    if event == "workflow_dispatch":
        require(payload["inputs"]["operation"] == op)
        return
    require(event == "workflow_run" and op in ("publish", "rollout"))
    run = payload["workflow_run"]
    require(payload["action"] == "completed" and run["event"] == "push"
            and run["head_repository"]["full_name"] == REPO and run["head_branch"] == "main"
            and run["head_sha"] == sha and run["conclusion"] == "success"
            and run["path"] == ".github/workflows/checks.yml" and run["run_attempt"] == 1)
    require(type(run["id"]) is int and run["id"] > 0)
    result = github(f"actions/runs/{run['id']}/attempts/1/jobs?per_page=100")
    jobs = result["jobs"]
    require(result["total_count"] == len(jobs) == 5)
    require({job["name"] for job in jobs} == {"source", "worker", "app", "frontend", "terraform"})
    require(all(job["conclusion"] == "success" and job["head_sha"] == sha for job in jobs))


def protected(op, sha):
    require(op in ("publish", "rollout", "rollback"))
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == "refs/heads/main")
    require(os.environ["GITHUB_RUN_ATTEMPT"] == "1")
    branch = github("branches/main")
    require(branch["protected"] is True and branch["commit"]["sha"] == sha)
    environment(op)


def environment(op):
    path = "environments/cloudpixels-" + ("publish" if op == "publish" else "deploy")
    env = github(path)
    require(env.get("can_admins_bypass") is False)
    require(any(r["type"] == "required_reviewers" and r.get("prevent_self_review") is True
                and r.get("reviewers") for r in env["protection_rules"]))
    require(env["deployment_branch_policy"]["custom_branch_policies"] is True)
    rules = github(path + "/deployment-branch-policies")
    require(rules["total_count"] == 1 and rules["branch_policies"][0]["name"] == "main"
            and rules["branch_policies"][0]["type"] == "branch")


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def approve(a, op, sha, now):
    require(a["operation"] == op and a["commit"] == sha and a["region"] == REGION)
    require(a["run_id"] == os.environ["GITHUB_RUN_ID"])
    require(re.fullmatch("[0-9a-f]{40}", sha) and re.fullmatch("[0-9]{12}", a["account"]))
    require(re.fullmatch("cloudpixels-[a-z0-9]{3,32}", a["name"]))
    require(all(a[key] is True for key in ("owner_approved", "user_approved", "eligible",
                "no_upgrade", "zero_personal_cost", "cleanup_and_risks_reviewed")))
    require(0 < (timestamp(a["expires"]) - now).total_seconds() <= 3600)
    require(timestamp(a["expires"]) < timestamp(a["cleanup_by"]) < timestamp(a["credits_expire"]))
    require(0 < Decimal(str(a["estimated_usd"])) <= Decimal(str(a["max_total_usd"])))
    if op != "publish":
        require(re.fullmatch("sha256:[a-f0-9]{64}", a["digest"]))
        if os.environ.get("GITHUB_EVENT_NAME") == "workflow_run":
            require(op == "rollout" and a["digest"] == os.environ.get("PUBLISHED_DIGEST"))
        require(re.fullmatch("[a-f0-9]{64}", a["plan_sha256"]))
        require(re.fullmatch("[A-Za-z0-9._~-]{1,1024}", a["version"]) and a["version"] != "null")
        require(re.fullmatch("[a-f0-9]{40}", a["image_commit"]))
        require((a["image_commit"] == sha) == (op == "rollout"))
        require(op != "rollback" or a["previously_verified"] is True)


def live(a):
    protected(a["operation"], a["commit"])
    role = "publisher" if a["operation"] == "publish" else "deployer"
    identity = aws("sts", "get-caller-identity")
    require(identity["Account"] == a["account"] and identity["Arn"] ==
            f"arn:aws:sts::{a['account']}:assumed-role/{a['name']}-{role}/cp-{a['run_id']}")
    plan = aws("freetier", "get-account-plan-state", "--region", "us-east-1")
    credit = plan["accountPlanRemainingCredits"]
    require(plan["accountId"] == a["account"] and plan["accountPlanType"] == "FREE"
            and plan["accountPlanStatus"] == "ACTIVE" and credit["unit"] == "USD")
    require(Decimal(str(credit["amount"])) > Decimal(str(a["max_total_usd"])))
    require(timestamp(plan["accountPlanExpirationDate"]) > timestamp(a["cleanup_by"]))
    approve(a, os.environ["OP"], os.environ["GITHUB_SHA"], datetime.now(timezone.utc))


def repository(a):
    return f"{a['account']}.dkr.ecr.{REGION}.amazonaws.com/{a['name']}-worker"


def digest(a, commit):
    result = aws("ecr", "batch-get-image", "--registry-id", a["account"],
                 "--repository-name", a["name"] + "-worker", "--image-ids", "imageTag=git-" + commit)
    require(not result["failures"] and len(result["images"]) == 1)
    require(result["images"][0]["imageManifestMediaType"] in (
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json"))
    return result["images"][0]["imageId"]["imageDigest"]


def publish(a):
    target = repository(a) + ":git-" + a["commit"]
    command("docker", "tag", "cloudpixels:" + a["commit"], target)
    with tempfile.TemporaryDirectory() as config:
        docker = ["docker", "--config", config]
        live(a)
        password = command("aws", "ecr", "get-login-password", "--region", REGION)
        command(*docker, "login", "--username", "AWS", "--password-stdin", target.split("/")[0],
                stdin=password)
        result = command(*docker, "push", target)
    actual = digest(a, a["commit"])
    require(re.fullmatch("sha256:[0-9a-f]{64}", actual) and ("digest: " + actual).encode() in result)
    print("Verified ECR manifest", actual)
    return actual


def has_unknown(value):
    if isinstance(value, dict):
        return any(map(has_unknown, value.values()))
    if isinstance(value, list):
        return any(map(has_unknown, value))
    return value is True


def only_fields(change, allowed):
    before, after = change["before"], change["after"]
    for key in before.keys() | after.keys() | change["after_unknown"].keys():
        if key not in allowed:
            require(before.get(key) == after.get(key) and not has_unknown(change["after_unknown"].get(key)))


def review(plan, a):
    variables = plan["variables"]
    require(variables["approved_account"]["value"] == a["account"]
            and variables["name"]["value"] == a["name"]
            and variables["release"]["value"]["digest"] == a["digest"])
    require(plan["terraform_version"] == "1.15.8" and plan["complete"] is True
            and plan["applyable"] is True and not plan.get("resource_drift") and not plan.get("action_invocations"))
    changes = {r["address"]: r["change"] for r in plan["resource_changes"]
               if r["change"]["actions"] != ["no-op"]}
    task = changes["aws_ecs_task_definition.worker[0]"]
    service = changes["aws_ecs_service.worker[0]"]
    require(len(changes) == 2 and task["actions"] == ["create", "delete"]
            and service["actions"] == ["update"])
    name = a["name"] + "-worker"
    require(task["after"]["family"] == service["after"]["name"] == name)
    require(service["after"]["cluster"] == f"arn:aws:ecs:{REGION}:{a['account']}:cluster/{name}")
    require(service["after_unknown"]["task_definition"] is True)
    only_fields(service, {"task_definition", "tags_all"})
    require(not service["before"].get("tags_all") and not service["after"].get("tags_all"))
    only_fields(task, {"container_definitions", "arn", "arn_without_revision", "revision", "id", "tags_all"})
    require(not task["before"].get("tags_all") and not task["after"].get("tags") and not task["after"].get("tags_all"))
    old, = json.loads(task["before"]["container_definitions"])
    new, = json.loads(task["after"]["container_definitions"])
    image = repository(a) + "@" + a["digest"]
    require(new["name"] == "worker" and new["image"] == image and old["image"] != image)
    require(dict(old, image=image) == new)


def verify_tasks(a, service):
    name = a["name"] + "-worker"
    count = service["runningCount"]
    require(service["desiredCount"] == count and service["pendingCount"] == 0)
    ids = aws("ecs", "list-tasks", "--cluster", name, "--service-name", name,
              "--desired-status", "RUNNING")["taskArns"]
    require(len(set(ids)) == len(ids) == count)
    if not ids:
        print("Zero tasks. Only the service configuration was verified.")
        return
    result = aws("ecs", "describe-tasks", "--cluster", name, "--tasks", *ids)
    require(not result["failures"] and len(result["tasks"]) == count)
    require({task["taskArn"] for task in result["tasks"]} == set(ids))
    for task in result["tasks"]:
        require(task["taskDefinitionArn"] == service["taskDefinition"] and task["lastStatus"] == "RUNNING")
        worker, = task["containers"]
        require(worker["name"] == "worker" and worker["lastStatus"] == "RUNNING"
                and worker.get("imageDigest") == a["digest"])
    print("Verified running worker count", count, "at digest", a["digest"])


def deploy(a):
    name = a["name"] + "-worker"
    bucket = a["name"] + "-state"
    live(a)
    require(digest(a, a["image_commit"]) == a["digest"])
    with tempfile.TemporaryDirectory() as private:
        path = Path(private) / "release.tfplan"
        command("aws", "s3api", "get-object", "--bucket", bucket, "--expected-bucket-owner", a["account"],
                "--key", f"reviewed/{a['commit']}/{a['plan_sha256']}.tfplan",
                "--version-id", a["version"], str(path))
        require(hashlib.sha256(path.read_bytes()).hexdigest() == a["plan_sha256"])
        command(*TF, "init", "-input=false", "-lockfile=readonly", "-backend-config=bucket=" + bucket,
                '-backend-config=allowed_account_ids=["' + a["account"] + '"]')
        review(json.loads(command(*TF, "show", "-json", str(path))), a)
        live(a)
        command(*TF, "apply", "-input=false", str(path))
    args = ["--cluster", name, "--services", name]
    command("aws", "ecs", "wait", "services-stable", *args)
    service, = aws("ecs", "describe-services", *args)["services"]
    task = aws("ecs", "describe-task-definition", "--task-definition", service["taskDefinition"])["taskDefinition"]
    container, = task["containerDefinitions"]
    require(task["family"] == name and container["image"] == repository(a) + "@" + a["digest"])
    verify_tasks(a, service)
    print("Stable ECS service configured at revision", task["revision"])
    return task["revision"], service["runningCount"]


def summary(a, manifest, deployment=None):
    """Only release identifiers and verified counts belong in the public summary."""
    require(re.fullmatch("sha256:[a-f0-9]{64}", manifest))
    lines = [f"### Worker {a['operation']}", f"- Release commit `{a['commit']}`",
             f"- Image commit `{a['image_commit'] if deployment else a['commit']}`",
             f"- ECR manifest `{manifest}`"]
    if deployment:
        revision, count = deployment
        require(type(revision) is int and revision > 0 and type(count) is int and count >= 0)
        lines.extend([f"- Stable ECS revision {revision}", f"- Verified running workers {count}"])
        if count == 0:
            lines.append("- Idle service. Only the configuration was verified.")
        lines.append("- Canary processing requires separate approval and evidence.")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print("\n".join(lines), file=out)


def main():
    op, sha = os.environ["OP"], os.environ["GITHUB_SHA"]
    event = os.environ["GITHUB_EVENT_NAME"]
    source(event, json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()), op, sha)
    if sys.argv[1] == "preflight":
        protected(op, sha)
        if event == "workflow_run" and op == "publish":
            environment("rollout")
        return
    a = json.loads(os.environ["APPROVAL"])
    approve(a, op, sha, datetime.now(timezone.utc))
    if sys.argv[1] == "role":
        role = "publisher" if op == "publish" else "deployer"
        print("::add-mask::" + a["account"])
        print("::add-mask::" + a["name"])
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"role=arn:aws:iam::{a['account']}:role/{a['name']}-{role}", file=out)
            print("account=" + a["account"], file=out)
        return
    require(sys.argv[1] == "execute" and os.environ["AWS_REGION"] == REGION)
    if op == "publish":
        actual = publish(a)
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("digest=" + actual, file=out)
        summary(a, actual)
    else:
        summary(a, a["digest"], deploy(a))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Release stopped. Check approval, protections and AWS state privately before retrying.")
