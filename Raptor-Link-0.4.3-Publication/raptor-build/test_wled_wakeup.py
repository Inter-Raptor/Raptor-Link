import sys,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'RaptorLink'))
from wled_worker import WledWorker

def wait_for(fn,seconds=3):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        if fn():return True
        time.sleep(.01)
    return bool(fn())

def target():return {'name':'Test','ip':'127.0.0.1','port':21324,'count':12}

class WakeTests(unittest.TestCase):
    def test_off_to_stream_uses_http_even_when_udp_commands_are_ignored(self):
        calls=[];frames=[]
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_udp_state',lambda self,p:True),patch.object(WledWorker,'_http',lambda self,p,timeout=None:calls.append(p.copy()) or {'success':True}),patch.object(WledWorker,'_send_frame',lambda self,f:frames.append(f) or True):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.off('off');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'))
                w.stream([(30,20,10)]*12,25,'auto');self.assertTrue(wait_for(lambda:bool(frames)))
                self.assertEqual(calls[-1],{'live':False,'on':True,'bri':255,'tt':0})
                n=len(calls);time.sleep(.12);self.assertEqual(len(calls),n)
            finally:w.close()
    def test_off_to_preset_rechecks_and_wakes_if_preset_left_device_off(self):
        calls=[];remote={'on':True,'ps':-1,'bri':255}
        def post(self,p,timeout=None):
            calls.append(p.copy())
            if 'ps' in p:remote.update(on=False,ps=p['ps'])
            elif 'on' in p:remote['on']=p['on']
            if 'bri' in p:remote['bri']=p['bri']
            return {'success':True}
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',post),patch.object(WledWorker,'_http_state',lambda self,timeout=.8:remote.copy()):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.off('off');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'))
                w.preset(7,'auto',brightness=123);self.assertTrue(wait_for(lambda:w.snapshot()['state']=='AUTONOMOUS'))
                self.assertEqual(remote,{'on':True,'ps':7,'bri':123});self.assertEqual(calls[-1],{'live':False,'on':True,'tt':0,'bri':123})
                self.assertFalse(w.snapshot()['pending_confirmation'])
                n=len(calls);time.sleep(.15);self.assertEqual(len(calls),n)
            finally:w.close()
    def test_preset_already_on_no_extra_write(self):
        calls=[]
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',lambda self,p,timeout=None:calls.append(p.copy()) or {'success':True}),patch.object(WledWorker,'_http_state',lambda self,timeout=.8:{'on':True,'ps':7}):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.off('off');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'))
                w.preset(7,'auto');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='AUTONOMOUS'));self.assertEqual(len(calls),2)
            finally:w.close()
    def test_native_resume_after_off_does_not_change_effect_or_brightness(self):
        calls=[];remote={'on':True,'ps':-1,'bri':72,'fx':9}
        def post(self,p,timeout=None):
            calls.append(p.copy());remote.update({k:v for k,v in p.items() if k in remote});return {'success':True}
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',post),patch.object(WledWorker,'_http_state',lambda self,timeout=.8:remote.copy()):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.native();self.assertTrue(wait_for(lambda:w.snapshot()['state']=='NATIVE'));self.assertEqual(calls,[])
                for _ in range(2):
                    w.off('off');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'));self.assertFalse(remote['on'])
                    w.native();self.assertTrue(wait_for(lambda:w.snapshot()['state']=='NATIVE'));self.assertTrue(remote['on']);self.assertFalse(w.snapshot()['commanded_off'])
                    self.assertEqual(calls[-1],{'live':False,'on':True,'tt':0});self.assertEqual(remote['fx'],9);self.assertEqual(remote['bri'],72)
                n=len(calls);remote['on']=False;time.sleep(.12);self.assertEqual(len(calls),n);self.assertFalse(remote['on'])
            finally:w.close()
    def test_native_does_not_wake_plain_hold(self):
        calls=[]
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',lambda self,p,timeout=None:calls.append(p.copy()) or {'success':True}):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.off('off');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'));w.hold('source missing');self.assertTrue(wait_for(lambda:w.snapshot()['state']=='HOLD'));self.assertEqual(len(calls),1)
            finally:w.close()
    def test_native_fallback_remains_pending_until_remote_on(self):
        remote={'on':True};calls=[];fail=[False]
        def post(self,p,timeout=None):
            if fail[0]:raise OSError('offline')
            calls.append(p.copy());remote.update(on=p['on']);return {'success':True}
        def udp(self,p):calls.append(p.copy());remote.update(on=p['on']);return True
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',post),patch.object(WledWorker,'_udp_state',udp),patch.object(WledWorker,'_http_state',lambda self,timeout=.8:remote.copy()):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01;w.HTTP_RETRY_BASE_SECONDS=.2
            try:
                w.off();self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'));fail[0]=True;w.native()
                self.assertTrue(wait_for(lambda:w.snapshot()['pending_confirmation']));self.assertTrue(w.snapshot()['commanded_off']);fail[0]=False
                self.assertTrue(wait_for(lambda:w.snapshot()['state']=='NATIVE'));self.assertFalse(w.snapshot()['commanded_off']);self.assertTrue(remote['on'])
            finally:w.close()

    def test_preset_dimming_does_not_reload_effect(self):
        calls=[];remote={'on':True,'ps':7,'bri':200,'fx':9}
        def post(self,p,timeout=None):
            calls.append(p.copy())
            if 'ps' in p:remote.update(on=True,ps=p['ps'],bri=200) # preset may override bri
            elif 'bri' in p:remote['bri']=p['bri']
            if 'on' in p:remote['on']=p['on']
            return {'success':True}
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',post),patch.object(WledWorker,'_http_state',lambda self,timeout=.8:remote.copy()):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.preset(7,brightness=100);self.assertTrue(wait_for(lambda:remote['bri']==100))
                for level in (65,20,255):w.preset(7,brightness=level)
                self.assertTrue(wait_for(lambda:remote['bri']==255));self.assertEqual(sum('ps' in p for p in calls),1)
                self.assertEqual(remote['fx'],9);self.assertEqual(calls[-1],{'bri':255,'tt':0})
            finally:w.close()
    def test_native_dimming_and_wake_preserves_effect(self):
        calls=[];remote={'on':True,'bri':200,'fx':9}
        def post(self,p,timeout=None):
            calls.append(p.copy());remote.update({k:v for k,v in p.items() if k in remote});return {'success':True}
        with patch.object(WledWorker,'_health_loop',lambda self:None),patch.object(WledWorker,'_release_realtime',lambda self:True),patch.object(WledWorker,'_http',post),patch.object(WledWorker,'_http_state',lambda self,timeout=.8:remote.copy()):
            w=WledWorker(target(),None);w.RELEASE_SETTLE_SECONDS=.01
            try:
                w.native(brightness=80);self.assertTrue(wait_for(lambda:remote['bri']==80))
                w.native(brightness=255);self.assertTrue(wait_for(lambda:remote['bri']==255))
                w.off();self.assertTrue(wait_for(lambda:w.snapshot()['state']=='OFF'))
                w.native(brightness=90);self.assertTrue(wait_for(lambda:remote['on'] and remote['bri']==90))
                self.assertEqual(remote['fx'],9);self.assertFalse(any('ps' in p for p in calls))
                remote['on']=False;w.native(brightness=60);time.sleep(.4);self.assertFalse(remote['on']);self.assertEqual(remote['bri'],90)
            finally:w.close()
