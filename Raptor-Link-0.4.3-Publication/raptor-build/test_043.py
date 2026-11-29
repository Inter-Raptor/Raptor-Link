import json,sys,unittest,copy,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'RaptorLink'))
from advanced import Controls,validate,DEFAULT
from profile_probe import candidate,matches
from wled_worker import WledWorker
ID='10000000-0000-4000-8000-000000000001'
class AdvancedTest(unittest.TestCase):
 def test_disabled_preserves(self):
  c=Controls.__new__(Controls);c.lock=threading.RLock();c.cfg=copy.deepcopy(DEFAULT);c.active=ID;c.white=False
  self.assertEqual(c.overlay({'ip':'192.168.1.80'}),(None,255,False,False))
 def test_profile_mapping(self):
  c=Controls.__new__(Controls);c.lock=threading.RLock();c.cfg=validate({**DEFAULT,'enabled':True,'follow':True,'brightness':100,'mappings':{ID:{'192.168.1.80':3}}});c.active=ID;c.white=False
  self.assertEqual(c.overlay({'ip':'192.168.1.80'}),(3,100,False,False));self.assertEqual(c.overlay({'ip':'192.168.1.175'}),(-1,100,False,False))
 def test_candidate(self):
  known={ID:'blue'};self.assertEqual(matches(ID.encode('utf-16-le'),known)[0][0],ID);self.assertEqual(candidate({'ok':True,'raw':[ID]},known)[0],ID);self.assertIsNone(candidate({'ok':False,'raw':[ID]},known)[0])
 def test_brightness(self):
  self.assertEqual(WledWorker._command_payload(None,{'mode':'preset','preset':3,'brightness':100})['bri'],100);self.assertNotIn('bri',WledWorker._command_payload(None,{'mode':'preset','preset':3}))
 def test_invalid_mode(self):
  with self.assertRaises(ValueError):validate({**DEFAULT,'brightness':256})

 def test_enable_is_applied_and_preserves_config(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
   c=Controls(SimpleNamespace(want_run=False,keep_awake=False),Path(td)/'controls.json')
   try:
    self.assertFalse(c.snapshot()['config']['enabled'])
    c.cfg['brightness']=100
    self.assertTrue(c.set_enabled(True)['config']['enabled'])
    self.assertTrue(c.engine.want_run)
    self.assertEqual(c.cfg['brightness'],100)
    c.command('mode','off');self.assertTrue(c.overlay({'ip':'x'})[-1])
    self.assertFalse(c.set_enabled(False)['config']['enabled'])
    self.assertEqual(c.overlay({'ip':'x'}),(None,255,False,False))
   finally:c.close()

 def test_rgb_override_scope(self):
  c=Controls.__new__(Controls);c.lock=threading.RLock();c.cfg=validate({**DEFAULT,'enabled':True,'rgb_icue':True,'rgb_icue_idle':True,'brightness':100});c.white=False
  settings={'idle_seconds':60,'lock_off':True}
  self.assertIsNone(c.rgb_override(0,False,settings,True))
  self.assertEqual(c.rgb_override(60,False,settings,True),0)
  c.cfg['mode']='force';self.assertIsNone(c.rgb_override(80,True,settings,True))
  c.white=True;self.assertEqual(c.rgb_override(80,True,settings,True),100)
  c.cfg['mode']='off';self.assertEqual(c.rgb_override(0,False,settings,True),0)
  self.assertIsNone(c.rgb_override(0,False,settings,False))
  c.cfg['rgb_icue']=False;self.assertIsNone(c.rgb_override(0,False,settings,True))
 def test_rgb_sdk_ownership(self):
  from icue_worker import RgbOverride
  from unittest.mock import Mock
  dll=Mock();dll.CorsairRequestControl.return_value=0;dll.CorsairSetLedColors.return_value=0;dll.CorsairReleaseControl.return_value=0
  r=RgbOverride(dll);d=[{'id':'keyboard','positions':[{'id':1}]},{'id':'hub','positions':[{'id':2}]}]
  self.assertEqual(r.apply(76,d,0)['applied'],2);self.assertEqual(dll.CorsairRequestControl.call_count,2)
  self.assertEqual(dll.CorsairSetLedColors.call_args.args[2][0].r,76)
  r.apply(76,d,1);self.assertEqual(dll.CorsairSetLedColors.call_count,2)
  r.apply(0,d,2);self.assertEqual(dll.CorsairSetLedColors.call_args.args[2][0].r,0)
  self.assertEqual(r.apply(None,d,3)['owned'],0);self.assertEqual(dll.CorsairReleaseControl.call_count,2)
 def test_rgb_sdk_refusal_is_not_success(self):
  from icue_worker import RgbOverride
  from unittest.mock import Mock
  dll=Mock();dll.CorsairRequestControl.return_value=2
  r=RgbOverride(dll);d=[{'id':'keyboard','positions':[{'id':1}]}]
  s=r.apply(76,d,0);self.assertEqual(s['applied'],0);self.assertIn('keyboard',s['errors']);dll.CorsairSetLedColors.assert_not_called()
 def test_save_associations_preserves_other_settings(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
   c=Controls(SimpleNamespace(want_run=False,keep_awake=False),Path(td)/'controls.json')
   try:
    c.cfg['mqtt']['password']='test-secret';c.cfg['brightness']=123;c.cfg['rgb_icue']=True
    result=c.save_associations({'mappings':{ID:{'192.168.1.80':7}},'follow':True,'cycle':[ID],'brightness':0})
    self.assertEqual(result['config']['mappings'][ID]['192.168.1.80'],7)
    self.assertTrue(c.cfg['follow']);self.assertEqual(c.cfg['brightness'],123);self.assertTrue(c.cfg['rgb_icue']);self.assertEqual(c.cfg['mqtt']['password'],'test-secret');self.assertNotIn('password',result['config']['mqtt'])
    self.assertEqual(json.loads(c.path.read_text())['mappings'][ID]['192.168.1.80'],7)
   finally:c.close()
 def test_single_mapping_save_preserves_other_profiles_and_options(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  B='10000000-0000-4000-8000-000000000002'
  with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
   c=Controls(SimpleNamespace(want_run=False,keep_awake=False),Path(td)/'controls.json')
   try:
    c.known={ID:'Bleu',B:'Vert'};c.cfg['mappings']={B:{'192.168.1.80':2}};c.cfg['mqtt']['password']='test-secret';c.cfg['brightness']=123
    c.save_mapping(ID,'192.168.1.80',7);c.save_mapping(ID,'192.168.1.175',{'type':'icue','device':'keyboard'})
    self.assertEqual(c.cfg['mappings'][B]['192.168.1.80'],2);self.assertEqual(c.cfg['mappings'][ID]['192.168.1.80'],7)
    self.assertEqual(c.cfg['mappings'][ID]['192.168.1.175']['device'],'keyboard');self.assertEqual(c.cfg['brightness'],123);self.assertFalse(c.cfg['enabled']);self.assertEqual(c.cfg['mqtt']['password'],'test-secret')
    c.save_rgb_options({'rgb_icue':True,'rgb_icue_idle':True});self.assertTrue(c.cfg['rgb_icue_idle']);self.assertEqual(c.cfg['mqtt']['password'],'test-secret')
    with self.assertRaises(ValueError):c.save_mapping('00000000-0000-0000-0000-000000000000','192.168.1.80',1)
   finally:c.close()
 def test_follow_opt_in_enables_without_other_settings(self):
  from unittest.mock import patch
  from types import SimpleNamespace
  with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
   c=Controls(SimpleNamespace(want_run=False,keep_awake=False),Path(td)/'controls.json')
   try:
    self.assertFalse(c.cfg['enabled']);self.assertFalse(c.cfg['mqtt']['enabled'])
    c.save_associations({'follow':True,'mappings':{ID:{'192.168.1.80':3}}})
    self.assertTrue(c.cfg['enabled']);self.assertTrue(c.engine.want_run)
    self.assertFalse(c.cfg['mqtt']['enabled']);self.assertFalse(c.cfg['rgb_icue'])
   finally:c.close()
 def test_profile_only_registration_and_override_advanced_routes(self):
  import time
  from unittest.mock import patch
  from engine import Engine
  with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
   e=Engine(Path(td)/'config.json',True)
   c=None
   try:
    e.save({'settings':{'fade_in':0},'targets':[{'name':'Original','ip':'192.168.1.80','count':12,'routes':[{'source':'solid','start':1,'end':12,'color':[10,20,30]}]}]})
    original=copy.deepcopy(e.config['targets'][0]['routes']);e.want_run=True
    cfg=e.add_profile_light('192.168.1.175');self.assertEqual(cfg['targets'][1]['routes'],[]);self.assertEqual(cfg['targets'][1]['count'],160);self.assertTrue(e.want_run)
    with self.assertRaises(ValueError):e.add_profile_light('192.168.1.175')
    c=Controls(e,Path(td)/'controls.json');e.controls=c
    c.active=ID;c.save_associations({'follow':True,'mappings':{ID:{'192.168.1.80':7,'192.168.1.175':9}}})
    end=time.monotonic()+3
    while time.monotonic()<end:
     st=e.snapshot()['targets']
     if 'Preset WLED 7' in st.get('192.168.1.80','') and 'Preset WLED 9' in st.get('192.168.1.175',''):break
     time.sleep(.05)
    self.assertIn('Preset WLED 7',st.get('192.168.1.80',''));self.assertIn('Preset WLED 9',st.get('192.168.1.175',''))
    self.assertEqual(e.config['targets'][0]['routes'],original)
    c.save_associations({'follow':False})
    end=time.monotonic()+3
    while time.monotonic()<end:
     snap=e.snapshot()
     if 'En attente' in snap['targets'].get('192.168.1.175','') and snap['frames'].get('192.168.1.80'):break
     time.sleep(.05)
    self.assertIn('Animation locale WLED',snap['targets']['192.168.1.175']);self.assertEqual(snap['frames']['192.168.1.80'][0],(10,20,30))
   finally:
    if c:c.close()
    e.shutdown()
 def test_simple_sync_is_per_profile_and_preserves_legacy_routes(self):
  import time
  from unittest.mock import patch
  from engine import Engine
  with tempfile.TemporaryDirectory() as td, patch.object(Controls,'loop',lambda self:None):
   e=Engine(Path(td)/'config.json',True);c=None
   try:
    e.save({'settings':{'fade_in':0},'targets':[{'name':'Original','ip':'192.168.1.80','count':12,'routes':[{'source':'solid','start':1,'end':12,'color':[10,20,30]}]}]})
    original=copy.deepcopy(e.config['targets'][0]['routes'])
    c=Controls(e,Path(td)/'controls.json');e.controls=c;c.active=ID
    B='10000000-0000-4000-8000-000000000002'
    c.save_associations({'follow':True,'mappings':{ID:{'192.168.1.80':{'type':'icue','device':'demo-keyboard','model':'K95 RGB PLATINUM · Démonstration'}},B:{'192.168.1.80':2}}})
    end=time.monotonic()+3
    while time.monotonic()<end:
     frame=e.snapshot()['frames'].get('192.168.1.80',[])
     if frame and any(x!=(10,20,30) and x!=(0,0,0) for x in frame):break
     time.sleep(.05)
    self.assertTrue(frame and any(x!=(10,20,30) and x!=(0,0,0) for x in frame))
    self.assertEqual(e.config['targets'][0]['routes'],original)
    c.active=B
    end=time.monotonic()+3
    while time.monotonic()<end:
     st=e.snapshot()['targets'].get('192.168.1.80','')
     if 'Preset WLED 2' in st:break
     time.sleep(.05)
    self.assertIn('Preset WLED 2',st);self.assertEqual(e.config['targets'][0]['routes'],original)
    c.set_ui_mode('advanced');self.assertEqual(c.cfg['ui_mode'],'advanced');self.assertTrue(c.cfg['follow'])
    c.set_ui_mode('simple');self.assertEqual(c.cfg['ui_mode'],'simple');self.assertEqual(c.cfg['mappings'][B]['192.168.1.80'],2)
    cfg=e.simple_idle({'seconds':180,'lock_off':True});self.assertTrue(e.want_run);self.assertEqual(cfg['settings']['idle_seconds'],180);self.assertEqual(cfg['targets'][0]['routes'],original)
   finally:
    if c:c.close()
    e.shutdown()
 def test_simple_source_reconnect_and_absent_device(self):
  c=Controls.__new__(Controls);c.lock=threading.RLock();c.active=ID;c.white=False
  t={'ip':'192.168.1.80','count':12,'routes':[]}
  c.cfg=validate({**DEFAULT,'enabled':True,'follow':True,'mappings':{ID:{t['ip']:{'type':'icue','device':'old','model':'K95','serial':'s'}}}})
  devices=[{'id':'new','model':'K95','serial':'s','positions':[{'id':2,'x':5,'y':0},{'id':1,'x':0,'y':0}]}]
  self.assertEqual(c.sync_target(t,devices)['routes'][0]['ids'],[1,2]);self.assertEqual(c.sync_target(t,devices)['routes'][0]['device'],'new')
  self.assertEqual(c.sync_target(t,[])['routes'][0]['ids'],[]);self.assertEqual(t['routes'],[])

 def test_simple_idle_selects_targets_without_changing_routes(self):
  from engine import Engine
  from features import gate
  import datetime
  with tempfile.TemporaryDirectory() as td:
   e=Engine(Path(td)/'config.json',True)
   try:
    e.save({'settings':{},'targets':[{'name':'A','ip':'192.168.1.80','count':12,'idle_seconds':60,'routes':[{'source':'solid','start':1,'end':12,'color':[10,20,30]}]},{'name':'B','ip':'192.168.1.175','count':12,'routes':[],'profile_only':True}]})
    e.want_run=True;old=copy.deepcopy(e.config['targets'][0]['routes'])
    cfg=e.simple_idle({'seconds':120,'lock_off':False,'targets':{'192.168.1.80':True,'192.168.1.175':False}})
    a,b=cfg['targets'];self.assertIsNone(a['idle_seconds']);self.assertEqual(b['idle_seconds'],0);self.assertEqual(a['routes'],old);self.assertTrue(e.want_run)
    now=datetime.datetime.now();self.assertFalse(gate(a,cfg['settings'],now,121,False,False)[0]);self.assertTrue(gate(b,cfg['settings'],now,121,False,False)[0]);self.assertTrue(gate(a,cfg['settings'],now,121,False,True)[0])
    with self.assertRaises(ValueError):e.simple_idle({'seconds':120,'targets':{'bad':True}})
   finally:e.shutdown()
