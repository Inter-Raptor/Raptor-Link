"""Read-only Corsair cooling diagnostic. No configuration is changed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pprint

ACTION = 'com.corsair.icue.cooling'


def actions(obj):
    if isinstance(obj, dict):
        if obj.get('UUID') == ACTION:
            yield obj
        for value in obj.values():
            yield from actions(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from actions(value)


def cooling_entries(obj):
    for action in actions(obj):
        settings = action.get('Settings') or {}
        if not isinstance(settings, dict):
            continue
        for cfg in settings.get('configurations') or []:
            if not isinstance(cfg, dict):
                continue
            device = cfg.get('device')
            if not isinstance(device, dict) or not isinstance(device.get('id'), str) or not device['id']:
                continue
            presets = [cfg.get('coolingPreset')] + (cfg.get('coolingPresets') or [])
            for preset in presets:
                if isinstance(preset, dict) and isinstance(preset.get('id'), str) and preset['id']:
                    yield (str(device.get('name') or '(sans nom)'), device['id'], str(preset.get('name') or '(sans nom)'), preset['id'])


def scan_buttons():
    root = Path(os.environ.get('APPDATA', '')) / 'Elgato' / 'StreamDeck'
    found = set()
    if not root.is_dir():
        return found
    for folder in root.glob('Profiles*'):
        if not folder.is_dir():
            continue
        for path in folder.rglob('manifest.json'):
            try:
                if path.stat().st_size <= 8_000_000:
                    found.update(cooling_entries(json.loads(path.read_text(encoding='utf-8-sig'))))
            except (OSError, ValueError, TypeError, RecursionError):
                continue
    return found


