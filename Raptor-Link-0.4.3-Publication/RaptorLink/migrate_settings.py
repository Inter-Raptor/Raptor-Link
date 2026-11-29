"""Local install-time backup and explicit opt-in preview import. No network."""
import argparse
import datetime
import json
import os
import shutil
import tempfile
from pathlib import Path

FILES = ('config.json', 'controls.json', 'engagement.json')

def migrate(base, use_preview=False):
    base = Path(base)
    stable, preview = base/'AuroraWLED', base/'AuroraWLED-043-preview'
    sources = (stable, preview)
    if not any((d/n).is_file() for d in sources for n in FILES):
        return None
    root = base/'AuroraWLED-backups'
    root.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-'), dir=root))
    for directory in sources:
        for name in FILES:
            src = directory/name
            if src.is_file():
                dst = backup/directory.name/name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    if not use_preview:
        return backup
    if not (preview/'config.json').is_file():
        raise ValueError('Configuration de préversion introuvable')
    # Validate all inputs before changing anything. Keep engagement history and other stable data.
    names = [name for name in ('config.json','controls.json') if (preview/name).is_file()]
    for name in names:
        if not isinstance(json.loads((preview/name).read_text(encoding='utf-8-sig')), dict):
            raise ValueError('Configuration JSON invalide : '+name)
    stable.mkdir(parents=True,exist_ok=True)
    replaced=[]
    try:
        for name in names:
            tmp=stable/(name+'.migration.tmp')
            shutil.copy2(preview/name,tmp)
            os.replace(tmp,stable/name)
            replaced.append(name)
    except Exception:
        for name in replaced:
            prior=backup/stable.name/name
            if prior.exists():shutil.copy2(prior,stable/name)
            else:(stable/name).unlink(missing_ok=True)
        raise
    finally:
        for name in names:(stable/(name+'.migration.tmp')).unlink(missing_ok=True)
    return backup

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--import-preview',action='store_true');args=p.parse_args()
    migrate(Path(os.environ['LOCALAPPDATA']),args.import_preview)
