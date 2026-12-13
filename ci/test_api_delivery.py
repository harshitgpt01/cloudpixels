import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
import api_delivery


class ApiDelivery(unittest.TestCase):
    def test_generated_plan_is_validated_and_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'cp';root.mkdir();(root/'api.zip').write_bytes(b'api');(root/'ui.zip').write_bytes(b'ui')
            digest=base64.b64encode(hashlib.sha256(b'api').digest()).decode();calls=[]
            change={'actions':['update'],'before':{'function_name':'cloudpixels-demo-api','source_code_hash':'old'},'after':{'function_name':'cloudpixels-demo-api','source_code_hash':digest},'after_unknown':{}}
            plan={'complete':True,'applyable':True,'variables':{'approved_account':{'value':'123456789012'},'name':{'value':'cloudpixels-demo'}},'resource_changes':[{'address':'aws_lambda_function.api','change':change}]}
            def run(cmd,**kwargs):
                calls.append(cmd)
                return SimpleNamespace(stdout=json.dumps({'Account':'123456789012'} if cmd[0]=='aws' else plan))
            env={'AWS_ACCOUNT_ID':'123456789012','CLOUDPIXELS_NAME':'cloudpixels-demo','RUNNER_TEMP':tmp}
            self.assertTrue(api_delivery.execute(env,run))
            planned=next(x for x in calls if 'plan' in x);applied=next(x for x in calls if 'apply' in x)
            self.assertEqual(next(x[5:] for x in planned if x.startswith('-out=')),applied[-1]);self.assertIn('-lock=true',applied)
            plan['resource_changes'].append({'address':'aws_cognito_user_pool.users','change':{'actions':['delete']}});calls.clear()
            with self.assertRaises(ValueError):api_delivery.execute(env,run)
            self.assertFalse(any('apply' in x for x in calls))
