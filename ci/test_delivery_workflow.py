import unittest
from pathlib import Path
import delivery_changes


class WorkflowStructure(unittest.TestCase):
    def test_ci_dependency_precedes_change_selection(self):
        workflow = Path('.github/workflows/delivery.yml').read_text()
        self.assertIn('uses: ./.github/workflows/checks.yml', workflow)
        self.assertIn('needs: checks', workflow)
        self.assertIn('needs: [checks, changes]', workflow)
        self.assertIn('needs: [checks, changes, api]', workflow)
        self.assertIn("needs.checks.result == 'success'", workflow)
        self.assertIn("needs.changes.result == 'success'", workflow)
        self.assertIn("needs.api.result == 'success' || needs.api.result == 'skipped'", workflow)
        self.assertIn("needs.changes.outputs.api == 'true'", workflow)
        self.assertIn("needs.changes.outputs.frontend == 'true'", workflow)
        self.assertIn("vars.CLOUDPIXELS_CD_ENABLED == 'true'", workflow)

    def test_worker_change_does_not_select_frontend(self):
        selected = delivery_changes.select(['worker/images.py'])
        self.assertTrue(selected['worker'])
        self.assertFalse(selected['frontend'])

    def test_failed_publish_blocks_worker_rollout(self):
        workflow = Path('.github/workflows/delivery.yml').read_text()
        self.assertIn('needs: [checks, changes, worker_publish]', workflow)
        self.assertIn("needs.worker_publish.result == 'success'", workflow)
        self.assertIn("needs.changes.outputs.worker == 'true'", workflow)
