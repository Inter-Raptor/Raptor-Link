import sys, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'RaptorLink'))
from advanced import Controls
from mqtt_bridge import decode_command
from engine import Engine

class StartupMqttTest(unittest.TestCase):
    def test_cycle_both_directions_and_queued_steps(self):
        ids=['00000000-0000-0000-0000-00000000000'+str(i) for i in (1,2,3)]
        with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
            c=Controls(SimpleNamespace(want_run=False,keep_awake=False),Path(td)/'controls.json')
            try:
                c.set_enabled(True);c.known=dict(zip(ids,['A','B','C']));c.active=ids[0]
                for _ in range(3):c.command(*decode_command('raptor-link','raptor-link/action/set','next'))
                for expected in [ids[1],ids[2],ids[0]]:
                    job=c.resolve_profile_job(c.jobs.get_nowait());self.assertEqual(job['id'],expected);c.active=expected # confirmed iCUE read
                for expected in [ids[2],ids[1],ids[0]]:
                    c.command('previous');job=c.resolve_profile_job(c.jobs.get_nowait());self.assertEqual(job['id'],expected);c.active=expected
                c.cfg['cycle']=[ids[2],ids[0]];c.command('next');self.assertEqual(c.resolve_profile_job(c.jobs.get_nowait())['id'],ids[2])
            finally:c.close()
    def test_mqtt_commands(self):
        prefix='raptor-link'
        self.assertEqual(decode_command(prefix,prefix+'/power/set','OFF'),('off',None))
        self.assertEqual(decode_command(prefix,prefix+'/power/set','ON'),('normal',None))
        for b in (0,128,255):self.assertEqual(decode_command(prefix,prefix+'/brightness/set',str(b)),('brightness',b))
        with self.assertRaises(ValueError):decode_command(prefix,prefix+'/brightness/set','256')
        self.assertEqual(decode_command(prefix,'wrong/action/set','next'),('none',None))
    def test_startup_preferences_preserve_other_config(self):
        with tempfile.TemporaryDirectory() as td:
            e=Engine(Path(td)/'config.json',True)
            try:
                e.save({'settings':{'idle_seconds':90},'targets':[]});rev=e.revision
                for enabled,minimized in [(True,True),(True,False),(False,True)]:
                    s=e.startup_options({'startup':enabled,'startup_minimized':minimized})['settings'];self.assertEqual((s['startup'],s['startup_minimized']),(enabled,minimized));self.assertEqual(s['idle_seconds'],90);self.assertEqual(e.revision,rev)
                with self.assertRaises(ValueError):e.startup_options({'startup':1,'startup_minimized':True})
            finally:e.shutdown()
