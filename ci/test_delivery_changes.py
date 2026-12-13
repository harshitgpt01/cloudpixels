import unittest
import delivery_changes


class Changes(unittest.TestCase):
    def test_worker_only_does_not_publish_frontend(self):
        self.assertEqual(delivery_changes.select(['worker/images.py']), {'api': False, 'frontend': False, 'worker': True})

    def test_frontend_only_does_not_deploy_worker(self):
        self.assertEqual(delivery_changes.select(['frontend/src/main.tsx']), {'api': False, 'frontend': True, 'worker': False})

    def test_shared_worker_jobs_affects_api_and_worker(self):
        self.assertEqual(delivery_changes.select(['worker/jobs.py']), {'api': True, 'frontend': False, 'worker': True})

    def test_combined_change_selects_both(self):
        self.assertEqual(delivery_changes.select(['api/service.py', 'frontend/src/main.tsx']), {'api': True, 'frontend': True, 'worker': False})
