"""Validate and apply the exact saved Terraform plan with state locking."""
import json
import subprocess
import sys

import delivery_plan


def execute(kind, account, name, expected, directory, plan, run=subprocess.run):
    identity = run(['aws', 'sts', 'get-caller-identity', '--output', 'json'], check=True, capture_output=True)
    if json.loads(identity.stdout)['Account'] != account:
        raise ValueError('AWS account mismatch')
    rendered = run(['terraform', '-chdir=' + directory, 'show', '-json', plan], check=True, capture_output=True)
    data = json.loads(rendered.stdout)
    changed = {'api': delivery_plan.api, 'worker': delivery_plan.worker}[kind](data, account, name, expected)
    if changed:
        run(['terraform', '-chdir=' + directory, 'apply', '-input=false', '-lock=true', '-lock-timeout=30s', plan], check=True, capture_output=True)
    return changed


if __name__ == '__main__':
    try:
        print('applied' if execute(*sys.argv[1:]) else 'unchanged')
    except Exception:
        sys.exit('Delivery stopped; inspect account and plan privately')
