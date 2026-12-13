import json
import unittest
from types import SimpleNamespace
import delivery_apply


class DeliveryApply(unittest.TestCase):
    def test_wrong_account_stops_before_plan(self):
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            return SimpleNamespace(stdout=json.dumps({'Account': '000000000000'}))
        with self.assertRaises(ValueError):
            delivery_apply.execute('api', '123456789012', 'cloudpixels-demo', 'hash', 'infra/app', 'plan', run)
        self.assertEqual(len(calls), 1)

    def test_rejected_plan_never_applies(self):
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            data = {'Account':'123456789012'} if cmd[0] == 'aws' else {'complete': True, 'variables': {'approved_account': {'value':'123456789012'}, 'name': {'value':'cloudpixels-demo'}}, 'resource_changes':[{'address':'unrelated','change':{'actions':['delete']}}]}
            return SimpleNamespace(stdout=json.dumps(data))
        with self.assertRaises(ValueError):
            delivery_apply.execute('api', '123456789012', 'cloudpixels-demo', 'hash', 'infra/app', 'plan', run)
        self.assertEqual(len(calls), 2)

    def test_allowed_plan_applies_same_file_with_lock(self):
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            if cmd[0] == 'aws': data = {'Account':'123456789012'}
            else:
                change = {'actions':['update'], 'before':{'function_name':'cloudpixels-demo-api','source_code_hash':'old'}, 'after':{'function_name':'cloudpixels-demo-api','source_code_hash':'hash'}, 'after_unknown':{}}
                data = {'complete':True,'applyable':True,'variables':{'approved_account':{'value':'123456789012'},'name':{'value':'cloudpixels-demo'}},'resource_changes':[{'address':'aws_lambda_function.api','change':change}]}
            return SimpleNamespace(stdout=json.dumps(data))
        self.assertTrue(delivery_apply.execute('api','123456789012','cloudpixels-demo','hash','infra/app','saved.tfplan',run))
        self.assertIn('-lock=true', calls[-1]); self.assertEqual(calls[-1][-1], 'saved.tfplan')
