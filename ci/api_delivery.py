"""Generate, inspect and apply a code-only app plan in the authenticated account."""
import base64
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import delivery_apply


def execute(env=os.environ, run=subprocess.run):
    account, name = env['AWS_ACCOUNT_ID'], env['CLOUDPIXELS_NAME']
    if not re.fullmatch(r'[0-9]{12}', account) or not re.fullmatch(r'cloudpixels-[a-z0-9]{3,32}', name):
        raise ValueError('Invalid deployment scope')
    identity = run(['aws','sts','get-caller-identity','--output','json'], check=True, capture_output=True)
    if json.loads(identity.stdout)['Account'] != account:
        raise ValueError('AWS account mismatch')
    root = Path(env['RUNNER_TEMP']) / 'cp'
    api, ui, plan = root / 'api.zip', root / 'ui.zip', root / 'api.tfplan'
    package_hash = base64.b64encode(hashlib.sha256(api.read_bytes()).digest()).decode()
    tf = ['terraform', '-chdir=infra/app']
    run(tf + ['init','-input=false','-lockfile=readonly','-backend-config=bucket='+name+'-state', '-backend-config=allowed_account_ids=["'+account+'"]'], check=True, capture_output=True)
    run(tf + ['plan','-input=false','-lock=true','-lock-timeout=30s','-var=name='+name, '-var=approved_account='+account, '-var=lambda_zip='+str(api), '-var=ui_lambda_zip='+str(ui), '-out='+str(plan)], check=True, capture_output=True)
    return delivery_apply.execute('api', account, name, package_hash, 'infra/app', str(plan), run=run)


if __name__ == '__main__':
    try:
        print('API plan applied' if execute() else 'API unchanged')
    except Exception:
        raise SystemExit('API delivery stopped; inspect plan and account privately')
