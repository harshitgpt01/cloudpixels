from boto3.dynamodb.types import TypeSerializer
from scripts.backfill_library import candidate


def row(job, job_id='a' * 64):
    return {'job_id':{'S':job_id},'revision':{'S':'rev'},'job':TypeSerializer().serialize(job)}


def test_backfill_only_uses_existing_ownership_and_creation():
    assert candidate(row({'owner':'owner-a','created':123})) == ('owner-a',123,'00000000000000000123#'+'a'*64)
    assert candidate(row({'created':123})) is None
    assert candidate(row({'owner':'owner-a'})) is None
    assert candidate(row({'owner':'owner-a','created':-1})) is None
    assert candidate(row({'owner':'owner-a','created':123}, 'invalid')) is None
    indexed = row({'owner':'owner-a','created':123}) | {'library_owner':{'S':'owner-a'}}
    assert candidate(indexed) is None
