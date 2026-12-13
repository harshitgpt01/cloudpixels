"""Conservative component selection for the main-push delivery workflow."""
import subprocess
import sys


def select(paths):
    result = {'api': False, 'frontend': False, 'worker': False}
    for path in paths:
        if path.startswith(('api/', 'worker/jobs.py', 'api/package.sh')):
            result['api'] = True
        if path.startswith(('frontend/', 'ui_server/')):
            result['frontend'] = True
        if path.startswith(('worker/', 'Dockerfile', 'requirements.txt', '.dockerignore')):
            result['worker'] = True
    return result


def main():
    before, after = sys.argv[1:]
    if not before or set(before) == {'0'}:
        raise ValueError('Missing previous revision; refusing to skip delivery')
    paths = subprocess.check_output(['git', 'diff', '--name-only', '--no-renames', before, after], text=True).splitlines()
    for name, changed in select(paths).items():
        print(f'{name}={str(changed).lower()}')


if __name__ == '__main__':
    main()
