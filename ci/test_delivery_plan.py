import unittest
import json
import delivery_plan as d


class DeliveryPlan(unittest.TestCase):
    def base(self):
        return {'complete': True, 'applyable': True, 'variables': {'approved_account': {'value': '123456789012'}, 'name': {'value': 'cloudpixels-demo'}}, 'resource_changes': []}

    def test_api_noop_and_code_only(self):
        plan = self.base()
        plan['resource_changes'] = [{'address': 'aws_lambda_function.api', 'change': {'actions': ['no-op'], 'after': {'function_name': 'cloudpixels-demo-api', 'source_code_hash': 'hash'}}}]
        self.assertFalse(d.api(plan, '123456789012', 'cloudpixels-demo', 'hash'))
        with self.assertRaises(ValueError): d.api(plan, '123456789012', 'cloudpixels-demo', 'other')
        change = {'actions': ['update'], 'before': {'function_name': 'cloudpixels-demo-api', 'source_code_hash': 'old', 'timeout': 10}, 'after': {'function_name': 'cloudpixels-demo-api', 'source_code_hash': 'hash', 'timeout': 10}, 'after_unknown': {}}
        plan['resource_changes'] = [{'address': 'aws_lambda_function.api', 'change': change}]
        self.assertTrue(d.api(plan, '123456789012', 'cloudpixels-demo', 'hash'))
        change['after']['timeout'] = 30
        with self.assertRaises(ValueError): d.api(plan, '123456789012', 'cloudpixels-demo', 'hash')

    def test_reject_unrelated_and_drift(self):
        plan = self.base()
        plan['resource_changes'] = [{'address': 'aws_cognito_user_pool.users', 'change': {'actions': ['update']}}]
        with self.assertRaises(ValueError): d.api(plan, '123456789012', 'cloudpixels-demo', 'hash')
        with self.assertRaises(ValueError): d.api(plan, '000000000000', 'cloudpixels-demo', 'hash')

    def test_worker_digest_and_unrelated_changes(self):
        plan = self.base()
        digest = 'sha256:' + 'b' * 64
        plan['variables']['release'] = {'value': {'digest': digest}}
        old = {'name': 'worker', 'image': 'old', 'essential': True}
        image = '123456789012.dkr.ecr.ap-south-1.amazonaws.com/cloudpixels-demo-worker@' + digest
        new = dict(old, image=image)
        task = {'actions': ['create', 'delete'], 'before': {'family': 'cloudpixels-demo-worker', 'container_definitions': json.dumps([old])}, 'after': {'family': 'cloudpixels-demo-worker', 'container_definitions': json.dumps([new])}, 'after_unknown': {}}
        service_value = {'name': 'cloudpixels-demo-worker', 'cluster': 'arn:aws:ecs:ap-south-1:123456789012:cluster/cloudpixels-demo-worker'}
        service = {'actions': ['update'], 'before': service_value, 'after': dict(service_value), 'after_unknown': {'task_definition': True}}
        plan['resource_changes'] = [{'address': 'aws_ecs_task_definition.worker[0]', 'change': task}, {'address': 'aws_ecs_service.worker[0]', 'change': service}]
        self.assertTrue(d.worker(plan, '123456789012', 'cloudpixels-demo', digest))
        service['after']['desired_count'] = 4
        with self.assertRaises(ValueError): d.worker(plan, '123456789012', 'cloudpixels-demo', digest)
        plan['resource_changes'] = []
        plan['resource_drift'] = [{}]
        with self.assertRaises(ValueError): d.api(plan, '123456789012', 'cloudpixels-demo', 'hash')
