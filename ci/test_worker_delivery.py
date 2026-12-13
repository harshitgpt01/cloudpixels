import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import worker_delivery as w


class WorkerDelivery(unittest.TestCase):
    def setUp(self):
        self.account='123456789012';self.name='cloudpixels-demo';self.sha='a'*40;self.digest='sha256:'+'b'*64;self.calls=[]
    def run_command(self, cmd, **kwargs):
        self.calls.append(cmd)
        if cmd[:3]==['aws','sts','get-caller-identity']: out=json.dumps({'Account':self.account}).encode()
        elif cmd[:3]==['aws','ecr','get-login-password']: out=b'private'
        elif cmd[:3]==['aws','ecr','batch-get-image']: out=json.dumps({'failures':[],'images':[{'imageId':{'imageDigest':self.digest},'imageManifestMediaType':'application/vnd.oci.image.manifest.v1+json'}]}).encode()
        elif cmd[0]=='docker' and 'push' in cmd: out=('digest: '+self.digest).encode()
        elif cmd[:3]==['aws','ecs','describe-services']: out=json.dumps({'services':[{'taskDefinition':'worker:1'}]}).encode()
        elif cmd[:3]==['aws','ecs','describe-task-definition']: out=json.dumps({'taskDefinition':{'family':self.name+'-worker','containerDefinitions':[{'name':'worker','image':self.account+'.dkr.ecr.ap-south-1.amazonaws.com/'+self.name+'-worker@'+self.digest}]}}).encode()
        else: out=b''
        return SimpleNamespace(stdout=out)
    def test_publish_and_digest_check(self):
        self.assertEqual(w.publish(self.account,self.name,self.sha,self.run_command),self.digest)
        self.assertTrue(any(x[0]=='docker' and 'push' in x for x in self.calls))
    def test_capture_previous(self):
        self.assertEqual(w.current_digest(self.account,self.name,self.run_command),self.digest)
    @patch('worker_delivery.delivery_apply.execute')
    def test_rollout_and_rollback_use_fresh_plan(self, apply):
        apply.return_value=True
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(w.rollout(self.account,self.name,self.digest,7,'https://example.invalid',tmp,self.run_command))
            self.assertTrue(w.rollout(self.account,self.name,'sha256:'+'c'*64,7,'https://example.invalid',tmp,self.run_command))
        self.assertEqual(sum('plan' in c for c in self.calls),2)
        self.assertEqual(apply.call_count,2)
