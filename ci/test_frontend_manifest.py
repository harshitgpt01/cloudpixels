import tempfile
import unittest
from pathlib import Path
import frontend_manifest


class FrontendManifest(unittest.TestCase):
    def test_assets_before_index_and_reject_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'assets').mkdir()
            (root / 'assets/app-123.js').write_text('example')
            (root / 'index.html').write_text('<script src="/assets/app-123.js"></script>')
            self.assertEqual([x['key'] for x in frontend_manifest.manifest(root)], ['assets/app-123.js', 'index.html'])
            (root / 'index.html').write_text('<script src="/assets/../secret.js"></script>')
            with self.assertRaises(ValueError): frontend_manifest.manifest(root)
            (root / 'index.html').write_text('<script src="/assets/missing.js"></script>')
            with self.assertRaises(ValueError): frontend_manifest.manifest(root)
