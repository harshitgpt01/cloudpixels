"""Owner-index backfill. Dry-run by default; never infer ownership or rewrite jobs."""
import argparse
from decimal import Decimal

import boto3
from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import ClientError


def candidate(row):
    if 'library_owner' in row or 'library_sort' in row or 'revision' not in row:
        return None
    job = TypeDeserializer().deserialize(row['job'])
    owner, created = job.get('owner'), job.get('created')
    if not isinstance(owner, str) or not owner or not isinstance(created, (int, Decimal)) or isinstance(created, bool) or created != int(created) or not 0 <= created < 10**20:
        return None
    job_id = row['job_id']['S']
    if len(job_id) != 64 or any(c not in '0123456789abcdef' for c in job_id):
        return None
    return owner, int(created), f'{int(created):020d}#{job_id}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--table', required=True)
    parser.add_argument('--approved-account', required=True)
    parser.add_argument('--apply', action='store_true', help='write only after separate plan and owner approval')
    args = parser.parse_args()
    session = boto3.Session(region_name='ap-south-1')
    if session.client('sts').get_caller_identity()['Account'] != args.approved_account:
        raise SystemExit('Account mismatch')
    db = session.client('dynamodb'); cursor = None; totals = dict(scanned=0, eligible=0, updated=0, skipped=0, conflicts=0)
    while True:
        options = {'TableName': args.table, 'ConsistentRead': True, 'ProjectionExpression': 'job_id, #job, #rev, library_owner, library_sort', 'ExpressionAttributeNames': {'#job':'job', '#rev':'revision'}}
        if cursor: options['ExclusiveStartKey'] = cursor
        response = db.scan(**options)
        for row in response.get('Items', []):
            totals['scanned'] += 1
            found = candidate(row)
            if not found:
                totals['skipped'] += 1
                continue
            totals['eligible'] += 1
            if not args.apply: continue
            owner, created, sort = found
            try:
                db.update_item(TableName=args.table, Key={'job_id':row['job_id']},
                    UpdateExpression='SET library_owner = :owner, library_sort = :sort',
                    ConditionExpression='attribute_not_exists(library_owner) AND attribute_not_exists(library_sort) AND #rev = :revision AND #job.#owner = :owner AND #job.#created = :created',
                    ExpressionAttributeNames={'#job':'job','#rev':'revision','#owner':'owner','#created':'created'},
                    ExpressionAttributeValues={':owner':{'S':owner},':sort':{'S':sort},':revision':row['revision'],':created':{'N':str(created)}})
                totals['updated'] += 1
            except ClientError as exc:
                if exc.response['Error']['Code'] != 'ConditionalCheckFailedException': raise
                totals['conflicts'] += 1
        cursor=response.get('LastEvaluatedKey')
        if not cursor: break
    print('Mode:', 'apply' if args.apply else 'dry-run', ';', ', '.join(f'{key}={value}' for key,value in totals.items()))


if __name__ == '__main__': main()
