import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'RaptorLink'))
from support import find_update
from migrate_settings import migrate

class ReleaseTest(unittest.TestCase):
    def test_only_stable_updates(self):
        releases=[dict(tag_name='v0.5.0',prerelease=True),dict(tag_name='v0.6.0',draft=True),dict(tag_name='v0.4.4',html_url='https://github.com/Inter-Raptor/Raptor-Link/releases/tag/v0.4.4')]
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(json.dumps(releases).encode())
            info=find_update('0.4.3')
        self.assertTrue(info['available']);self.assertEqual(info['version'],'0.4.4');self.assertFalse(info['prerelease'])
    def test_prerelease_alone_not_offered(self):
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(b'[{"tag_name":"v0.5.0","prerelease":true}]')
            self.assertFalse(find_update('0.4.3')['available'])
    def test_backup_keep_or_import(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);stable=base/'AuroraWLED';preview=base/'AuroraWLED-043-preview'
            stable.mkdir();preview.mkdir();(stable/'config.json').write_text('{"old":1}');(preview/'config.json').write_text('{"new":2}');(preview/'controls.json').write_text('{"brightness":123}');(stable/'engagement.json').write_text('{"rating":5}')
            b=migrate(base);self.assertEqual(json.loads((stable/'config.json').read_text()),{'old':1});self.assertTrue((b/preview.name/'controls.json').exists())
            b=migrate(base,True);self.assertEqual(json.loads((stable/'config.json').read_text()),{'new':2});self.assertEqual(json.loads((stable/'controls.json').read_text()),{'brightness':123});self.assertEqual(json.loads((stable/'engagement.json').read_text()),{'rating':5});self.assertEqual(json.loads((b/stable.name/'config.json').read_text()),{'old':1})
    def test_invalid_preview_does_not_replace(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);stable=base/'AuroraWLED';preview=base/'AuroraWLED-043-preview';stable.mkdir();preview.mkdir();(stable/'config.json').write_text('{}');(preview/'config.json').write_text('{"new":1}');(preview/'controls.json').write_text('invalid')
            with self.assertRaises(ValueError):migrate(base,True)
            self.assertEqual((stable/'config.json').read_text(),'{}');self.assertFalse((stable/'controls.json').exists())
