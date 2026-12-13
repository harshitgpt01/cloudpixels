"""Offline rehearsal of the unified worker rollback safety gate."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import worker_delivery as worker


class Rehearsal(unittest.TestCase):
    def test_only_recorded_processing_evidence_allows_rollback(self):
        account, name, digest = '123456789012', 'cloudpixels-demo', 'sha256:' + 'a' * 64
        def run(command, **kwargs):
            if command[:3] == ['aws', 'sts', 'get-caller-identity']:
                return SimpleNamespace(stdout=json.dumps({'Account':account}).encode())
            if command[:3] == ['aws', 's3api', 'get-object']:
                Path(command[-1]).write_text(json.dumps({'service':name+'-worker','digest':digest,'processing_verified':True,'evidence_reference':'redacted-evidence'}))
                return SimpleNamespace(stdout=b'{}')
            raise AssertionError('Unexpected command')
        worker.require_known_good(account, name, digest, run)
        with self.assertRaises(ValueError):
            worker.require_known_good(account, name, 'sha256:' + 'b' * 64, run)

    def test_zero_tasks_never_proves_processing(self):
        with patch('release.aws', return_value={'taskArns': []}), patch('builtins.print') as output:
            worker.release.verify_tasks({'name':'cloudpixels-demo','digest':'sha256:'+'a'*64}, {'runningCount':0,'desiredCount':0,'pendingCount':0})
            output.assert_called_once_with('Zero tasks. Only the service configuration was verified.')


class UnifiedWorkerRehearsal(unittest.TestCase):
    """Exercise release decisions with simulated external systems only."""
    def setUp(self):
        self.account='123456789012'; self.name='cloudpixels-demo'; self.old='sha256:'+'a'*64; self.new='sha256:'+'b'*64

    def test_publish_rollout_and_verified_rollback(self):
        from test_worker_delivery import WorkerDelivery
        from tempfile import TemporaryDirectory
        fixture=WorkerDelivery(); fixture.setUp()
        with patch('worker_delivery.delivery_apply.execute', return_value=True) as apply:
            self.assertEqual(worker.publish(fixture.account, fixture.name, fixture.sha, fixture.run_command), fixture.digest)
            with TemporaryDirectory() as directory:
                worker.rollout(fixture.account, fixture.name, fixture.digest, 7, 'https://example.invalid', directory, fixture.run_command)
                worker.rollout(fixture.account, fixture.name, self.old, 7, 'https://example.invalid', directory, fixture.run_command)
        self.assertEqual(apply.call_count, 2)
        self.assertEqual(sum('plan' in c for c in fixture.calls), 2)

    def test_rollback_entry_requires_evidence_before_fresh_plan(self):
        import os
        import sys
        env={'AWS_ACCOUNT_ID':self.account,'CLOUDPIXELS_NAME':self.name,'WORKER_LOG_DAYS':'7',
             'VITE_API_BASE_URL':'https://example.invalid','RUNNER_TEMP':'/tmp'}
        order=[]
        with patch.dict(os.environ,env), patch.object(sys,'argv',['worker_delivery.py','rollback',self.old]), \
             patch.object(worker,'require_known_good',side_effect=lambda *a: order.append('evidence')), \
             patch.object(worker,'rollout',side_effect=lambda *a: order.append('plan')):
            worker.main()
        self.assertEqual(order,['evidence','plan'])
        with patch.dict(os.environ,env), patch.object(sys,'argv',['worker_delivery.py','rollback',self.old]), \
             patch.object(worker,'require_known_good',side_effect=ValueError('missing')), \
             patch.object(worker,'rollout') as rollout:
            with self.assertRaises(ValueError): worker.main()
            rollout.assert_not_called()

    def test_missing_record_fails_closed(self):
        import subprocess
        def run(args, **kwargs):
            if args[:3] == ['aws','sts','get-caller-identity']:
                return SimpleNamespace(stdout=json.dumps({'Account':self.account}).encode())
            raise subprocess.CalledProcessError(1,args)
        with self.assertRaises(subprocess.CalledProcessError): worker.require_known_good(self.account,self.name,self.old,run)

    def test_changed_plan_stops_before_apply(self):
        from test_delivery_apply import DeliveryApply
        DeliveryApply('test_rejected_plan_never_applies').test_rejected_plan_never_applies()

    def test_wrong_running_digest_rejected(self):
        service={'runningCount':1,'desiredCount':1,'pendingCount':0,'taskDefinition':'worker:2'}
        task={'taskArn':'one','taskDefinitionArn':'worker:2','lastStatus':'RUNNING','containers':[{'name':'worker','lastStatus':'RUNNING','imageDigest':self.old}]}
        with patch('release.aws',side_effect=[{'taskArns':['one']},{'failures':[],'tasks':[task]}]):
            with self.assertRaises(ValueError): worker.release.verify_tasks({'name':self.name,'digest':self.new},service)
