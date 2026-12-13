import hashlib
import tempfile
import unittest
import os
import sys
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import frontend_delivery


class Response(BytesIO):
    status = 200


class FrontendDelivery(unittest.TestCase):
    def test_assets_first_and_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'assets').mkdir()
            (root / 'assets/app.js').write_bytes(b'js')
            (root / 'index.html').write_bytes(b'<script src="/assets/app.js"></script>')
            s3 = Mock()
            s3.get_object.side_effect = lambda **kw: {'Body': BytesIO((root / kw['Key']).read_bytes())}
            def fetch(url, timeout):
                return Response((root / ('assets/app.js' if url.endswith('/assets/app.js') else 'index.html')).read_bytes())
            frontend_delivery.publish(s3, 'bucket', '123456789012', root, 'https://example.invalid', fetch)
            self.assertEqual([call.kwargs['Key'] for call in s3.put_object.call_args_list], ['assets/app.js', 'index.html'])
            self.assertTrue(all(call.kwargs['ExpectedBucketOwner'] == '123456789012' for call in s3.put_object.call_args_list))
            with self.assertRaises(ValueError):
                frontend_delivery.publish(s3, 'bucket', '123456789012', root, 'https://example.invalid', lambda *a, **k: Response(b'wrong'))

    def test_bad_uploaded_asset_prevents_index_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / 'assets').mkdir()
            (root / 'assets/app.js').write_bytes(b'expected')
            (root / 'index.html').write_bytes(b'<script src="/assets/app.js"></script>')
            s3 = Mock()
            s3.get_object.return_value = {'Body': BytesIO(b'corrupt')}
            with self.assertRaises(ValueError):
                frontend_delivery.publish(s3, 'bucket', '123456789012', root, 'https://example.invalid')
            self.assertEqual([call.kwargs['Key'] for call in s3.put_object.call_args_list], ['assets/app.js'])

    def test_actual_entrypoint_uses_scoped_bucket_and_validates_account(self):
        env = {'AWS_ACCOUNT_ID':'123456789012','CLOUDPIXELS_NAME':'cloudpixels-demo',
               'VITE_API_BASE_URL':'https://abc123.execute-api.ap-south-1.amazonaws.com',
               'VITE_COGNITO_AUTHORITY':'https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_ABC123',
               'VITE_COGNITO_DOMAIN':'https://cloudpixels-demo-auth.auth.ap-south-1.amazoncognito.com',
               'VITE_COGNITO_CLIENT_ID':'abc123',
               'VITE_COGNITO_REDIRECT_URI':'https://abc123.execute-api.ap-south-1.amazonaws.com/callback'}
        s3 = Mock(); sts = Mock(); sts.get_caller_identity.return_value = {'Account':'123456789012'}
        s3.get_bucket_versioning.return_value = {'Status':'Enabled'}
        s3.get_public_access_block.return_value = {'PublicAccessBlockConfiguration':{'a':True,'b':True,'c':True,'d':True}}
        session = Mock(); session.client.side_effect = lambda name: sts if name == 'sts' else s3
        boto = Mock(); boto.Session.return_value = session
        with patch.dict(os.environ, env), patch.dict(sys.modules, {'boto3':boto}), patch('frontend_delivery.publish') as publish:
            frontend_delivery.main()
            publish.assert_called_once_with(s3, 'cloudpixels-demo-ui', '123456789012', 'frontend/dist', env['VITE_API_BASE_URL'])
            sts.get_caller_identity.return_value = {'Account':'000000000000'}
            with self.assertRaises(ValueError): frontend_delivery.main()

    def test_entrypoint_runs_publication_with_mocked_aws(self):
        env = {'AWS_ACCOUNT_ID':'123456789012','CLOUDPIXELS_NAME':'cloudpixels-demo',
               'VITE_API_BASE_URL':'https://abc123.execute-api.ap-south-1.amazonaws.com',
               'VITE_COGNITO_AUTHORITY':'https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_ABC123',
               'VITE_COGNITO_DOMAIN':'https://cloudpixels-demo-auth.auth.ap-south-1.amazoncognito.com',
               'VITE_COGNITO_CLIENT_ID':'abc123',
               'VITE_COGNITO_REDIRECT_URI':'https://abc123.execute-api.ap-south-1.amazonaws.com/callback'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); dist = root / 'frontend/dist'; (dist / 'assets').mkdir(parents=True)
            (dist / 'assets/app.js').write_bytes(b'js')
            (dist / 'index.html').write_bytes(b'<script src="/assets/app.js"></script>')
            s3 = Mock(); sts = Mock(); sts.get_caller_identity.return_value = {'Account':'123456789012'}
            s3.get_bucket_versioning.return_value = {'Status':'Enabled'}
            s3.get_public_access_block.return_value = {'PublicAccessBlockConfiguration':{'a':True,'b':True,'c':True,'d':True}}
            s3.get_object.side_effect = lambda **kw: {'Body':BytesIO((dist / kw['Key']).read_bytes())}
            session = Mock(); session.client.side_effect = lambda name: sts if name == 'sts' else s3
            boto = Mock(); boto.Session.return_value = session
            real_publish = frontend_delivery.publish
            def fetch(url, timeout): return Response((dist / ('assets/app.js' if url.endswith('/assets/app.js') else 'index.html')).read_bytes())
            def publish(*args): return real_publish(*args, fetch=fetch)
            cwd = os.getcwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ, env), patch.dict(sys.modules, {'boto3':boto}), patch('frontend_delivery.publish', side_effect=publish):
                    frontend_delivery.main()
            finally: os.chdir(cwd)
            self.assertEqual([call.kwargs['Key'] for call in s3.put_object.call_args_list], ['assets/app.js', 'index.html'])
