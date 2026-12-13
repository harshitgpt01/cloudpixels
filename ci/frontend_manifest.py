"""Validate frontend artifacts before any publication."""
import hashlib
import json
import re
import sys
from pathlib import Path


def manifest(root):
    root = Path(root)
    html = (root / 'index.html').read_text(encoding='utf-8')
    refs = re.findall(r'(?:src|href)="(/assets/[^"?#]+)"', html)
    if not refs or len(refs) != len(set(refs)):
        raise ValueError('Invalid asset references')
    paths = []
    for ref in refs:
        if not re.fullmatch(r'/assets/[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\.(?:js|css|png|jpg|jpeg|webp|svg|ico|woff2?)', ref):
            raise ValueError('Unsupported asset path')
        path = root / ref[1:]
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 4_000_000:
            raise ValueError('Missing or oversized asset')
        paths.append(path)
    paths.append(root / 'index.html')
    if paths[-1].stat().st_size > 4_000_000:
        raise ValueError('Index too large')
    return [{'key': path.relative_to(root).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for path in paths]


if __name__ == '__main__':
    try:
        print(json.dumps(manifest(sys.argv[1])))
    except Exception:
        sys.exit('Frontend artifact validation failed')
