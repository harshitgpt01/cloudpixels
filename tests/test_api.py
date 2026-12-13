import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from api.handler import dispatch
from api.service import Service
from worker.events import Upload
from worker.jobs import DAY, Jobs, claim


class Conflict(Exception):
    pass


class Table:
    exceptions = SimpleNamespace(ConditionalCheckFailedException=Conflict)
    def __init__(self):
        self.items = {}
    def get_item(self, *, Key, **kwargs):
        item = self.items.get(Key['job_id']['S'])
        return {'Item': item} if item else {}
    def update_item(self, *, Key, ExpressionAttributeValues, ConditionExpression, **kwargs):
        key, values = Key['job_id']['S'], ExpressionAttributeValues
        old = self.items.get(key)
        if (old is None and ConditionExpression != 'attribute_not_exists(job_id)') or (old and old['revision'] != values.get(':old')):
            raise Conflict
        row = dict(old or {}) | {'job_id': {'S': key}, 'revision': values[':next'], 'job': values[':job'], 'expires_at': values[':ttl']}
        if ':library_owner' in values:
            row.update(library_owner=values[':library_owner'], library_sort=values[':library_sort'])
        self.items[key] = row

    def query(self, **kwargs):
        owner = kwargs['ExpressionAttributeValues'][':owner']['S']
        rows = sorted((r for r in self.items.values() if r.get('library_owner', {}).get('S') == owner), key=lambda r: r['library_sort']['S'], reverse=True)
        start = kwargs.get('ExclusiveStartKey')
        if start:
            rows = [r for r in rows if r['library_sort']['S'] < start['library_sort']['S']]
        size = kwargs['Limit']; page = rows[:size]
        result = {'Items': page}
        if len(rows) > size:
            result['LastEvaluatedKey'] = {key: page[-1][key] for key in ('job_id','library_owner','library_sort')}
        return result


@pytest.fixture
def env():
    jobs, s3, clock = Jobs(Table(), 'jobs'), Mock(), Mock(return_value=1000)
    s3.generate_presigned_url.return_value = 'https://example.invalid/grant'
    return SimpleNamespace(jobs=jobs, s3=s3, clock=clock, service=Service(jobs, s3, 'inputs', 'outputs', clock))


def call(env, route, owner='alice', body=None, job_id='', query=None):
    return dispatch({'routeKey': route, 'requestContext': {'authorizer': {'jwt': {'claims': {'sub': owner}}}},
                     'body': json.dumps(body) if body is not None else None, 'pathParameters': {'id': job_id},
                     'queryStringParameters': query}, env.service)


def create(env):
    result = call(env, 'POST /jobs', body={'filename': 'photo.png', 'contentType': 'image/png', 'size': 123, 'width': 50, 'height': 100})
    assert result['statusCode'] == 201
    return json.loads(result['body'])['jobId']


@pytest.mark.parametrize('data', [None, {}, {'filename':'x','contentType':'image/gif','size':4},
    {'filename':'x','contentType':'image/png','size':10000001},
    {'filename':'x','contentType':'image/png','size':True},
    {'filename':'x','contentType':'image/png','size':1,'width':10},
    {'filename':'x','contentType':'image/png','size':1,'width':4097,'height':1}])
def test_invalid_registration(env, data):
    assert call(env, 'POST /jobs', body=data)['statusCode'] == 400
    assert not env.jobs.client.items


def test_owner_claim_and_download(env):
    job_id = create(env)
    job = env.jobs.read(job_id)
    assert job_id == hashlib.sha256(f"inputs\0{job['key']}".encode()).hexdigest()
    assert job['custom'] == [50, 100]
    assert env.s3.generate_presigned_url.call_args.kwargs['Params']['IfNoneMatch'] == '*'
    assert call(env, 'GET /jobs/{id}', owner='bob', job_id=job_id)['statusCode'] == 404
    assert call(env, 'GET /jobs/{id}/download', owner='bob', job_id=job_id)['statusCode'] == 404
    assert call(env, 'GET /jobs/{id}/download', job_id=job_id)['statusCode'] == 409
    upload = Upload('inputs', job['key'], 'a' * 32, 1001)
    env.clock.return_value = 1002
    processing = claim(env.jobs, upload, 1002)
    env.jobs.save(job_id, processing, processing | {'status':'succeeded','outputs':{'thumbnail':{'key':'private-key','width':300,'height':150,'format':'PNG'}}})
    status = json.loads(call(env, 'GET /jobs/{id}', job_id=job_id)['body'])
    assert status['outputs']['thumbnail']['width'] == 300 and 'private-key' not in json.dumps(status)
    assert call(env, 'GET /jobs/{id}/download', job_id=job_id, query={'variant':'thumbnail','disposition':'attachment'})['statusCode'] == 200
    assert env.s3.generate_presigned_url.call_args.kwargs['Params']['ResponseContentDisposition'] == 'attachment; filename="cloudpixels-thumbnail.png"'
    assert call(env, 'GET /jobs/{id}/download', job_id=job_id, query={'disposition':'invalid'})['statusCode'] == 400
    env.clock.return_value = 1001 + 7 * DAY - 5
    assert json.loads(call(env, 'GET /jobs/{id}/download', job_id=job_id)['body'])['expiresIn'] == 5
    env.clock.return_value += 5
    assert call(env, 'GET /jobs/{id}/download', job_id=job_id)['statusCode'] == 410
    assert json.loads(call(env, 'GET /jobs/{id}', job_id=job_id)['body'])['status'] == 'expired'


def test_abandoned_and_unauthenticated(env):
    job_id = create(env)
    env.clock.return_value += 300
    assert json.loads(call(env, 'GET /jobs/{id}', job_id=job_id)['body'])['status'] == 'expired'
    assert call(env, 'GET /jobs/{id}', owner='', job_id=job_id)['statusCode'] == 401


def test_library_is_owner_scoped_paginated_and_survives_worker_update(env):
    ids = []
    for i in range(23):
        env.clock.return_value = 1000 + i
        ids.append(create(env))
    other = call(env, 'POST /jobs', owner='bob', body={'filename':'b.png','contentType':'image/png','size':1})
    other_id = json.loads(other['body'])['jobId']
    job = env.jobs.read(ids[-1]); upload = Upload('inputs', job['key'], 'a' * 32, 1022)
    processing = claim(env.jobs, upload, 1023)
    env.jobs.save(ids[-1], processing, processing | {'status':'succeeded','outputs':{'thumbnail':{'key':'private','width':20,'height':10,'format':'PNG'}}})
    first = json.loads(call(env, 'GET /jobs')['body'])
    assert len(first['jobs']) == 20 and first['jobs'][0]['jobId'] == ids[-1]
    assert first['jobs'][0]['status'] == 'succeeded' and 'private' not in json.dumps(first)
    second = json.loads(call(env, 'GET /jobs', query={'cursor':first['nextCursor']})['body'])
    assert [x['jobId'] for x in second['jobs']] == list(reversed(ids[:3]))
    assert second['nextCursor'] is None
    # A fresh request/session uses the same durable store and authenticated subject.
    new_session = Service(env.jobs, env.s3, 'inputs', 'outputs', env.clock)
    assert new_session.list_jobs('alice')['jobs'][0]['jobId'] == ids[-1]
    assert [x['jobId'] for x in json.loads(call(env, 'GET /jobs', owner='bob')['body'])['jobs']] == [other_id]
    assert call(env, 'GET /jobs/{id}/download', owner='bob', job_id=ids[-1])['statusCode'] == 404
    assert call(env, 'GET /jobs', query={'cursor':'not valid!'})['statusCode'] == 400
    env.clock.return_value = 1023 + 7 * DAY
    assert json.loads(call(env, 'GET /jobs')['body'])['jobs'][0]['status'] == 'expired'
    assert call(env, 'GET /jobs/{id}/download', job_id=ids[-1])['statusCode'] == 410
