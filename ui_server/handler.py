"""Serve a small allowlist of UI objects; never expose arbitrary bucket keys."""
import base64
import os
import re
from contextlib import closing

import boto3
from botocore.exceptions import ClientError

MAX_BYTES = 4_000_000
ASSET = re.compile(r'^/assets/[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*[.](?:js|css|png|jpg|jpeg|webp|svg|ico|woff2?)$')
TYPES = {'js':'text/javascript; charset=utf-8', 'css':'text/css; charset=utf-8',
         'png':'image/png', 'jpg':'image/jpeg', 'jpeg':'image/jpeg', 'webp':'image/webp',
         'svg':'image/svg+xml', 'ico':'image/x-icon', 'woff':'font/woff', 'woff2':'font/woff2'}


def serve(event, s3, bucket):
    path = event.get('rawPath', '')
    method = event.get('requestContext', {}).get('http', {}).get('method')
    if method != 'GET':
        return {'statusCode': 405, 'body': 'Method not allowed'}
    if path in ('/', '/callback'):
        key, content_type, cache = 'index.html', 'text/html; charset=utf-8', 'no-store'
    elif ASSET.fullmatch(path):
        key = path[1:]
        content_type = TYPES[key.rsplit('.', 1)[1]]
        cache = 'public, max-age=31536000, immutable'
    else:
        return {'statusCode': 404, 'body': 'Not found'}
    try:
        result = s3.get_object(Bucket=bucket, Key=key)
        with closing(result['Body']) as body:
            if result['ContentLength'] > MAX_BYTES:
                return {'statusCode': 502, 'body': 'Asset too large'}
            data = body.read(MAX_BYTES + 1)
            if len(data) != result['ContentLength']:
                return {'statusCode': 502, 'body': 'Asset unavailable'}
    except ClientError as exc:
        if exc.response.get('Error', {}).get('Code') in ('NoSuchKey', '404', 'NotFound'):
            return {'statusCode': 404, 'body': 'Not found'}
        raise
    return {'statusCode': 200, 'isBase64Encoded': True, 'body': base64.b64encode(data).decode('ascii'),
            'headers': {'content-type': content_type, 'cache-control': cache, 'x-content-type-options': 'nosniff',
                        'referrer-policy': 'no-referrer'}}


def handler(event, context):
    return serve(event, boto3.client('s3'), os.environ['UI_BUCKET'])
