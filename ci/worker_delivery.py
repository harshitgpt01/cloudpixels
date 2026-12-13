"""Worker ECR publication and validated, locked ECS rollout."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import delivery_apply
import release


def command(args, run=subprocess.run, **kwargs):
    result = run(args, check=True, capture_output=True, **kwargs)
    return result.stdout


def aws(args, run=subprocess.run):
    return json.loads(command(['aws', *args, '--output', 'json', '--no-cli-pager'], run))


def identity(account, run):
    if not re.fullmatch(r'[0-9]{12}', account) or aws(['sts', 'get-caller-identity'], run)['Account'] != account:
        raise ValueError('Wrong AWS account')


def publish(account, name, sha, run=subprocess.run):
    identity(account, run)
    if not re.fullmatch(r'cloudpixels-[a-z0-9]{3,32}', name) or not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Invalid scope')
    repo = f'{account}.dkr.ecr.ap-south-1.amazonaws.com/{name}-worker'
    target = f'{repo}:git-{sha}'
    command(['docker','tag',f'cloudpixels:{sha}',target],run)
    with tempfile.TemporaryDirectory() as config:
        password = command(['aws','ecr','get-login-password','--region','ap-south-1'],run)
        command(['docker','--config',config,'login','--username','AWS','--password-stdin',repo.split('/')[0]],run,input=password)
        push = command(['docker','--config',config,'push',target],run).decode()
    result = aws(['ecr','batch-get-image','--registry-id',account,'--repository-name',name+'-worker','--image-ids','imageTag=git-'+sha],run)
    image, = result['images']
    digest = image['imageId']['imageDigest']
    if result['failures'] or not re.fullmatch(r'sha256:[0-9a-f]{64}',digest) or ('digest: '+digest) not in push or image['imageManifestMediaType'] not in ('application/vnd.docker.distribution.manifest.v2+json','application/vnd.oci.image.manifest.v1+json'):
        raise ValueError('Image digest mismatch')
    return digest


def current_digest(account, name, run=subprocess.run):
    identity(account,run)
    service, = aws(['ecs','describe-services','--cluster',name+'-worker','--services',name+'-worker'],run)['services']
    task=aws(['ecs','describe-task-definition','--task-definition',service['taskDefinition']],run)['taskDefinition']
    container, = task['containerDefinitions']
    prefix=f'{account}.dkr.ecr.ap-south-1.amazonaws.com/{name}-worker@'
    image=container['image']
    if task['family'] != name+'-worker' or container['name'] != 'worker' or not image.startswith(prefix) or not re.fullmatch(r'sha256:[0-9a-f]{64}',image[len(prefix):]):
        raise ValueError('Unexpected current image')
    return image[len(prefix):]


def require_known_good(account, name, digest, run=subprocess.run):
    """Only independently recorded successful processing evidence authorizes rollback."""
    identity(account, run)
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
        raise ValueError('Invalid rollback digest')
    key = 'known-good/' + name + '-worker/' + digest.split(':')[1] + '.json'
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / 'evidence.json')
        command(['aws', 's3api', 'get-object', '--bucket', name + '-state', '--expected-bucket-owner', account, '--key', key, path], run)
        with open(path) as record:
            evidence = json.load(record)
        if evidence.get('digest') != digest or evidence.get('service') != name + '-worker' or evidence.get('processing_verified') is not True or not evidence.get('evidence_reference'):
            raise ValueError('Rollback digest lacks verified processing evidence')


def rollout(account, name, digest, log_days, origin, workdir, run=subprocess.run):
    identity(account,run)
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',digest) or not str(log_days).isdigit(): raise ValueError('Invalid release')
    tf=['terraform','-chdir=infra/pipeline']
    command(tf+['init','-input=false','-lockfile=readonly','-backend-config=bucket='+name+'-state','-backend-config=allowed_account_ids=["'+account+'"]'],run)
    plan=str(Path(workdir)/'worker.tfplan')
    release=json.dumps({'digest':digest,'log_days':int(log_days)},separators=(',',':'))
    command(tf+['plan','-input=false','-lock=true','-lock-timeout=30s','-var=name='+name,'-var=approved_account='+account,'-var=enable_scaling=true','-var=browser_origin='+origin,'-var=release='+release,'-out='+plan],run)
    return delivery_apply.execute('worker',account,name,digest,'infra/pipeline',plan,run=run)


def main():
    account,name=os.environ['AWS_ACCOUNT_ID'],os.environ['CLOUDPIXELS_NAME'];operation=sys.argv[1]
    if operation=='publish': print(publish(account,name,os.environ['GITHUB_SHA']))
    elif operation=='current': print(current_digest(account,name))
    elif operation=='rollout': rollout(account,name,sys.argv[2],os.environ['WORKER_LOG_DAYS'],os.environ['VITE_API_BASE_URL'],os.environ['RUNNER_TEMP'])
    elif operation=='rollback':
        require_known_good(account, name, sys.argv[2])
        rollout(account,name,sys.argv[2],os.environ['WORKER_LOG_DAYS'],os.environ['VITE_API_BASE_URL'],os.environ['RUNNER_TEMP'])
    elif operation=='verify':
        digest = sys.argv[2]
        if current_digest(account, name) != digest: raise ValueError('Service image mismatch')
        service, = aws(['ecs','describe-services','--cluster',name+'-worker','--services',name+'-worker'])['services']
        release.verify_tasks({'name':name,'digest':digest}, service)
    else: raise ValueError('Invalid operation')


if __name__ == '__main__':
    try: main()
    except Exception: raise SystemExit('Worker delivery stopped; inspect state privately')
