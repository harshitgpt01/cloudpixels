import base64
from io import BytesIO
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError
from ui_server.handler import MAX_BYTES, serve


def event(path, method='GET'):
    return {'rawPath': path, 'requestContext': {'http': {'method': method}}}


@pytest.mark.parametrize(('path','key','content_type'), [('/', 'index.html', 'text/html'),
    ('/callback', 'index.html', 'text/html'), ('/assets/index-abc123.js', 'assets/index-abc123.js', 'text/javascript'),
    ('/assets/index-abc123.css', 'assets/index-abc123.css', 'text/css')])
def test_serves_allowed_files(path, key, content_type):
    s3 = Mock()
    s3.get_object.return_value = {'Body': BytesIO(b'example'), 'ContentLength': 7}
    result = serve(event(path), s3, 'private-ui')
    s3.get_object.assert_called_once_with(Bucket='private-ui', Key=key)
    assert result['statusCode'] == 200 and base64.b64decode(result['body']) == b'example'
    assert result['headers']['content-type'].startswith(content_type)


@pytest.mark.parametrize('path', ['/jobs', '/callback/other', '/index.html', '/assets/../index.html',
                                  '/assets/config.json', '/assets/a.js/evil'])
def test_rejects_unexpected_paths(path):
    s3 = Mock()
    assert serve(event(path), s3, 'private-ui')['statusCode'] == 404
    s3.get_object.assert_not_called()


def test_method_missing_and_oversize():
    s3 = Mock()
    assert serve(event('/', 'POST'), s3, 'bucket')['statusCode'] == 405
    s3.get_object.side_effect = ClientError({'Error': {'Code': 'NoSuchKey'}}, 'GetObject')
    assert serve(event('/'), s3, 'bucket')['statusCode'] == 404
    s3.get_object.side_effect = None
    s3.get_object.return_value = {'Body': BytesIO(), 'ContentLength': MAX_BYTES + 1}
    assert serve(event('/'), s3, 'bucket')['statusCode'] == 502
