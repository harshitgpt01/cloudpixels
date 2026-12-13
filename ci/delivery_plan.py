"""Fail-closed validation of generated Terraform plans for automatic delivery."""
import json
import re
import sys


def require(value):
    if not value:
        raise ValueError('Delivery plan outside authorized scope')


def unknown(value):
    if isinstance(value, dict):
        return any(unknown(v) for v in value.values())
    if isinstance(value, list):
        return any(unknown(v) for v in value)
    return value is True


def changed_only(change, allowed):
    before, after = change['before'], change['after']
    for key in before.keys() | after.keys() | change['after_unknown'].keys():
        if key not in allowed:
            require(before.get(key) == after.get(key) and not unknown(change['after_unknown'].get(key)))


def common(plan, account, name):
    require(re.fullmatch(r'[0-9]{12}', account) and re.fullmatch(r'cloudpixels-[a-z0-9]{3,32}', name))
    require(plan.get('complete') is True and not plan.get('resource_drift') and not plan.get('action_invocations'))
    variables = plan['variables']
    require(variables['approved_account']['value'] == account and variables['name']['value'] == name)
    return {r['address']: r['change'] for r in plan['resource_changes'] if r['change']['actions'] != ['no-op']}


def api(plan, account, name, package_hash):
    changes = common(plan, account, name)
    if not changes:
        resources = {r['address']: r['change'] for r in plan['resource_changes']}
        change = resources['aws_lambda_function.api']
        require(change['actions'] == ['no-op'] and change['after']['function_name'] == name + '-api')
        require(change['after']['source_code_hash'] == package_hash)
        return False
    require(plan.get('applyable') is True)
    require(set(changes) == {'aws_lambda_function.api'})
    change = changes['aws_lambda_function.api']
    require(change['actions'] == ['update'])
    require(change['after']['function_name'] == name + '-api')
    require(change['after']['source_code_hash'] == package_hash)
    changed_only(change, {'source_code_hash', 'filename', 'last_modified', 'code_sha256', 'qualified_arn', 'qualified_invoke_arn', 'version'})
    return True


def worker(plan, account, name, digest):
    changes = common(plan, account, name)
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', digest))
    require(plan['variables']['release']['value']['digest'] == digest)
    if not changes:
        resources = {r['address']: r['change'] for r in plan['resource_changes']}
        task = resources['aws_ecs_task_definition.worker[0]']
        require(task['actions'] == ['no-op'] and task['after']['family'] == name + '-worker')
        container, = json.loads(task['after']['container_definitions'])
        require(container['name'] == 'worker' and container['image'] == f'{account}.dkr.ecr.ap-south-1.amazonaws.com/{name}-worker@{digest}')
        return False
    require(plan.get('applyable') is True)
    require(set(changes) == {'aws_ecs_task_definition.worker[0]', 'aws_ecs_service.worker[0]'})
    task, service = changes['aws_ecs_task_definition.worker[0]'], changes['aws_ecs_service.worker[0]']
    require(task['actions'] == ['create', 'delete'] and service['actions'] == ['update'])
    require(task['after']['family'] == service['after']['name'] == name + '-worker')
    require(service['after']['cluster'] == f'arn:aws:ecs:ap-south-1:{account}:cluster/{name}-worker')
    require(service['after_unknown'].get('task_definition') is True)
    changed_only(service, {'task_definition', 'tags_all'})
    changed_only(task, {'container_definitions', 'arn', 'arn_without_revision', 'revision', 'id', 'tags_all'})
    require(not service['before'].get('tags_all') and not service['after'].get('tags_all'))
    require(not task['before'].get('tags_all') and not task['after'].get('tags') and not task['after'].get('tags_all'))
    old, = json.loads(task['before']['container_definitions'])
    new, = json.loads(task['after']['container_definitions'])
    image = f'{account}.dkr.ecr.ap-south-1.amazonaws.com/{name}-worker@{digest}'
    require(new['name'] == 'worker' and new['image'] == image and old['image'] != image)
    require(dict(old, image=image) == new)
    return True


def main():
    kind, account, name, expected = sys.argv[1:]
    plan = json.load(sys.stdin)
    result = {'api': api, 'worker': worker}[kind](plan, account, name, expected)
    print('apply' if result else 'unchanged')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('Delivery plan rejected; inspect privately')
