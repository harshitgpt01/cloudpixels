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
