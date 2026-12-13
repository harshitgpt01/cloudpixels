"""Validate public frontend delivery settings before building or publishing."""
import os
import re


def settings(env):
    name = env['CLOUDPIXELS_NAME']
    account = env['AWS_ACCOUNT_ID']
    api = env['VITE_API_BASE_URL']
    authority = env['VITE_COGNITO_AUTHORITY']
    domain = env['VITE_COGNITO_DOMAIN']
    client = env['VITE_COGNITO_CLIENT_ID']
    if not (re.fullmatch(r'cloudpixels-[a-z0-9]{3,32}', name) and re.fullmatch(r'\d{12}', account)
            and re.fullmatch(r'https://[a-z0-9]+\.execute-api\.ap-south-1\.amazonaws\.com', api)
            and re.fullmatch(r'https://cognito-idp\.ap-south-1\.amazonaws\.com/ap-south-1_[A-Za-z0-9]+', authority)
            and domain == f'https://{name}-auth.auth.ap-south-1.amazoncognito.com'
            and re.fullmatch(r'[a-z0-9]+', client)
            and env['VITE_COGNITO_REDIRECT_URI'] == api + '/callback'):
        raise ValueError('Invalid public frontend configuration')
    return {'ui_bucket': {'value': name + '-ui'}, 'api_url': {'value': api}}


if __name__ == '__main__':
    try:
        settings(os.environ)
        print('Public frontend configuration valid')
    except (KeyError, ValueError):
        raise SystemExit('Invalid public frontend configuration')
