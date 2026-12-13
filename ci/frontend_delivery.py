"""Publish and verify a validated UI build using a scoped S3 client."""
import hashlib
import mimetypes
import urllib.request
import os
from pathlib import Path

from frontend_manifest import manifest
from frontend_config import settings


def publish(s3, bucket, owner, root, origin, fetch=urllib.request.urlopen):
    root = Path(root)
    files = manifest(root)
    for item in files[:-1]:
        path = root / item['key']
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != item['sha256']:
            raise ValueError('Build changed during publication')
        content_type = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        s3.put_object(Bucket=bucket, Key=item['key'], Body=body, ContentType=content_type, ExpectedBucketOwner=owner)
        stored = s3.get_object(Bucket=bucket, Key=item['key'], ExpectedBucketOwner=owner)
        with stored['Body'] as stream:
            if hashlib.sha256(stream.read()).hexdigest() != item['sha256']:
                raise ValueError('Uploaded asset verification failed')
    index = files[-1]
    body = (root / 'index.html').read_bytes()
    if hashlib.sha256(body).hexdigest() != index['sha256']:
        raise ValueError('Build changed during publication')
    s3.put_object(Bucket=bucket, Key='index.html', Body=body, ContentType='text/html; charset=utf-8', ExpectedBucketOwner=owner)
    for path in ['/', '/callback'] + ['/' + item['key'] for item in files[:-1]]:
        expected = files[-1]['sha256'] if path in ('/', '/callback') else next(item['sha256'] for item in files if '/' + item['key'] == path)
        with fetch(origin + path, timeout=20) as response:
            if response.status != 200 or hashlib.sha256(response.read()).hexdigest() != expected:
                raise ValueError('Deployed frontend verification failed')


def main():
    import boto3
    session = boto3.Session(region_name='ap-south-1')
    owner = os.environ['AWS_ACCOUNT_ID']
    if session.client('sts').get_caller_identity()['Account'] != owner:
        raise ValueError('AWS account mismatch')
    outputs = settings(os.environ)
    bucket = outputs['ui_bucket']['value']
    origin = outputs['api_url']['value']
    name = os.environ['CLOUDPIXELS_NAME']
    if bucket != name + '-ui' or not origin.startswith('https://'):
        raise ValueError('Unexpected deployment target')
    s3 = session.client('s3')
    if s3.get_bucket_versioning(Bucket=bucket, ExpectedBucketOwner=owner).get('Status') != 'Enabled':
        raise ValueError('UI bucket versioning is required for index recovery')
    if not all(s3.get_public_access_block(Bucket=bucket, ExpectedBucketOwner=owner)['PublicAccessBlockConfiguration'].values()):
        raise ValueError('UI bucket must remain private')
    publish(s3, bucket, owner, 'frontend/dist', origin)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Frontend delivery failed; inspect privately')
