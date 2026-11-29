"""Optional controls: independent from the 0.4.2 config and render engine."""
import copy,json,os,queue,shutil,subprocess,threading,time,uuid
from pathlib import Path
from profile_probe import profiles

DEFAULT={'ui_mode':'simple','enabled':False,'follow':False,'mode':'auto','brightness':255,'brightness_adjusted':False,'rgb_icue':False,'rgb_icue_idle':False,'mappings':{},'cycle':[],'cooling':[], 'mqtt':{'enabled':False,'host':'','port':1883,'user':'','password':'','prefix':'raptor-link','discovery':True,'remote_topic':'','actions':{'on':'normal','off':'off','on_double':'next','brightness_move_to_level':'brightness'}}}
def uid(v):return str(uuid.UUID(str(v)))
def optional_python():
    root=Path(__file__).resolve().parent
    bundled=root/'runtime'/'python.exe'
    if bundled.is_file() and (root/'runtime'/'Lib'/'PySide6'/'__init__.py').is_file() and (root/'runtime'/'Lib'/'paho'/'mqtt'/'client.py').is_file():return str(bundled)
    p=root.parent/'.venv-raptor'/'Scripts'/'python.exe'
    if not p.is_file():raise RuntimeError('Dépendances isolées absentes : lancez Installer-dependances-optionnelles.cmd')
    return str(p)

def validate(raw):
    c=copy.deepcopy(DEFAULT);c.update(raw);c['enabled']=bool(c['enabled']);c['follow']=bool(c['follow']);c['rgb_icue']=bool(c['rgb_icue']);c['rgb_icue_idle']=bool(c['rgb_icue_idle']);c['brightness']=int(c['brightness'])
    c['brightness_adjusted']=bool(c.get('brightness_adjusted') or c['brightness']!=255)
    if not 0<=c['brightness']<=255 or c['mode'] not in ('auto','force','off'):raise ValueError('Mode ou luminosité invalide')
    if c['ui_mode'] not in ('simple','advanced'):c['ui_mode']='simple'
    m={}
    for k,v in c['mappings'].items():
        entries={}
        for ip,p in v.items():
            if isinstance(p,dict):
                if p.get('type')!='icue' or not str(p.get('device','')).strip():raise ValueError('Périphérique iCUE requis')
                entries[str(ip)]={'type':'icue','device':str(p['device'])[:128],'model':str(p.get('model',''))[:128],'serial':str(p.get('serial',''))[:128]}
            else:
                value=int(p)
                if -1<=value<=250:entries[str(ip)]=value
        m[uid(k)]=entries
    c['mappings']=m;c['cycle']=list(dict.fromkeys(uid(v) for v in c['cycle']))
    c['cooling']=[{'name':str(v['name'])[:100],'id':uid(v['id']),'preset':uid(v['preset'])} for v in c['cooling']][:64]
    mq=copy.deepcopy(DEFAULT['mqtt']);mq.update(c['mqtt']);mq['port']=int(mq['port']);mq['prefix']=str(mq['prefix']).strip('/')
    if not 1<=mq['port']<=65535 or not mq['prefix'] or any(ch in mq['prefix'] for ch in '#+\0'):raise ValueError('Paramètres MQTT invalides')
    if mq['enabled'] and not str(mq['host']).strip():raise ValueError('Adresse MQTT requise')
    if any(ch in str(mq['remote_topic']) for ch in '#+\0'):raise ValueError('Topic télécommande exact requis')
    if any(v not in ('none','normal','off','white','next','previous','brightness','toggle') for v in mq['actions'].values()):raise ValueError('Action MQTT invalide')
    c['mqtt']=mq;return c

class Controls:
    def __init__(self,engine,path):
        self.engine=engine;self.path=Path(path);self.lock=threading.RLock();self.stop=threading.Event();self.jobs=queue.Queue(32);self.active=None;self.known={};self.error='';self.confidence='';self.white=False;self.mqtt_status='Désactivé';self.mqtt_proc=None;self.mqtt_key=None;self.mqtt_retry=0;self.mqtt_endpoint=None;self.last_brightness=255;self.previous_awake=None
        try:self.cfg=validate(json.loads(self.path.read_text(encoding='utf-8')))
        except Exception:self.cfg=copy.deepcopy(DEFAULT)
        self.thread=threading.Thread(target=self.loop,daemon=True);self.thread.start()
        if self.cfg['enabled']:self.mode(self.cfg['mode'])
    def write(self):
        tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(self.cfg,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,self.path)
    def save(self,data):
        with self.lock:
            incoming=copy.deepcopy(data);mq=incoming.get('mqtt',{});
            if 'password' not in mq:mq['password']=self.cfg['mqtt']['password']
            incoming['mqtt']=mq;new=validate(incoming);was_enabled=self.cfg['enabled'];old_mode=self.cfg['mode'];self.cfg=new;self.write()
            if not new['enabled']:
                self.white=False;self.active=None
                if self.previous_awake is not None:self.engine.keep_awake=self.previous_awake;self.previous_awake=None
                while True:
                    try:self.jobs.get_nowait()
                    except queue.Empty:break
        if new['enabled'] and (not was_enabled or new['mode']!=old_mode):self.mode(new['mode'])
        return self.snapshot()
    def save_associations(self,data):
        """Persist only profile mappings, without affecting MQTT or other controls."""
        if not isinstance(data,dict):raise ValueError('Associations invalides')
        with self.lock:
            incoming=copy.deepcopy(self.cfg)
            for k in ('mappings','follow','cycle'):
                if k in data:incoming[k]=copy.deepcopy(data[k])
            if data.get('follow') is True:incoming['enabled']=True
            return self.save(incoming)
    def save_mapping(self,profile,ip,value):
        """Change only a single mapping, preserving other profiles and settings."""
        with self.lock:
            ident=uid(profile)
            if ident not in self.known:raise ValueError('Profil iCUE inconnu')
            incoming=copy.deepcopy(self.cfg)
            incoming['mappings'].setdefault(ident,{})[str(ip)]=value
            return self.save(incoming)
    def save_rgb_options(self,data):
        with self.lock:
            incoming=copy.deepcopy(self.cfg)
            for k in ('rgb_icue','rgb_icue_idle'):
                if k in data:
                    if not isinstance(data[k],bool):raise ValueError('Option RGB invalide')
                    incoming[k]=data[k]
            return self.save(incoming)
    def refresh_local_profiles(self):
        # Read-only listing on UI request, even before optional controls are enabled.
        if self.engine.demo or self.cfg['enabled']:return
        now=time.monotonic()
        with self.lock:
            if now<getattr(self,'local_scan_due',0):return
            self.local_scan_due=now+2
        found=profiles()
        with self.lock:
            if not self.cfg['enabled']:self.known=found
    def set_ui_mode(self,value):
        if value not in ('simple','advanced'):raise ValueError('Mode interface inconnu')
        with self.lock:
            self.cfg['ui_mode']=value;self.write()
        return self.snapshot()
    def sync_target(self,t,devices):
        p,_,white,_=self.overlay(t)
        if white or not isinstance(p,dict):return t
        candidates=[d for d in devices if d.get('provider','icue')=='icue']
        device=next((d for d in candidates if d['id']==p['device']),None)
        if device is None:
            matches=[d for d in candidates if (p['serial'] and d.get('serial')==p['serial']) or (not p['serial'] and p['model'] and d.get('model')==p['model'])]
            if len(matches)==1:device=matches[0]
        # Whole device is the simple mapping; advanced per-LED routes are untouched.
        t=copy.deepcopy(t)
        ids=[int(x['id']) for x in sorted(device.get('positions',[]),key=lambda x:(x.get('y',0),x.get('x',0),x['id']))] if device else []
        t['routes']=[{'source':'icue','start':1,'end':t['count'],'device':device['id'] if device else p['device'],'ids':ids,'mapping':'stretch','brightness':100,'smooth':0,'offset':0,'reverse':False}]
        return t
    def set_enabled(self,enabled):
        if not isinstance(enabled,bool):raise ValueError('Activation invalide')
        with self.lock:
            incoming=copy.deepcopy(self.cfg);incoming['enabled']=enabled
            return self.save(incoming)
    def snapshot(self):
        with self.lock:
            c=copy.deepcopy(self.cfg);c['mqtt'].pop('password',None)
            return {'config':c,'profiles':dict(self.known),'active':self.active,'error':self.error,'confidence':self.confidence,'white':self.white,'mqtt_status':self.mqtt_status,'running_requested':bool(self.engine.want_run),'rgb_status':self.engine.icue.snapshot().get('rgb_override',{}) if getattr(self.engine,'icue',None) else {}}
    def mode(self,m):
        if m not in ('auto','force','off'):raise ValueError('Mode inconnu')
        with self.lock:
            if not self.cfg['enabled']:raise ValueError('Activez les commandes rapides')
            if self.previous_awake is None:self.previous_awake=self.engine.keep_awake
            self.cfg['mode']=m;self.write();self.engine.want_run=True;self.engine.keep_awake=m=='force'
    def command(self,action,value=None):
        with self.lock:
            if not self.cfg['enabled']:raise ValueError('Commandes facultatives désactivées')
            if action=='mode':self.mode(str(value))
            elif action=='off':self.mode('off')
            elif action=='normal':
                self.white=False
                if self.cfg['brightness']==0:self.cfg['brightness']=self.last_brightness
                self.mode('auto')
            elif action=='white':self.white=True;self.mode('force')
            elif action=='toggle':self.mode('auto' if self.cfg['mode']=='off' else 'off')
            elif action=='brightness':
                b=int(value)
                if not 0<=b<=255:raise ValueError('Luminosité 0 à 255')
                if b:self.last_brightness=b
                self.cfg['brightness']=b;self.cfg['brightness_adjusted']=True;self.write()
            elif action in ('profile','next','previous'):
                if action=='profile':
                    try:ident=uid(value)
                    except ValueError:
                        matches=[i for i,n in self.known.items() if n==value]
                        if len(matches)!=1:raise ValueError('Nom absent ou ambigu ; utiliser son identifiant')
                        ident=matches[0]
                    if ident not in self.known:raise ValueError('Profil iCUE inconnu')
                    self.jobs.put_nowait({'op':'profile','id':ident})
                else:
                    if not self.known:raise ValueError('Aucun profil disponible')
                    # Resolve relative commands in the worker, not against a stale UI snapshot.
                    self.jobs.put_nowait({'op':'profile_step','direction':1 if action=='next' else -1})
            elif action=='cooling':
                i=int(value)
                if not 0<=i<len(self.cfg['cooling']):raise ValueError('Préréglage inconnu')
                item=self.cfg['cooling'][i];self.jobs.put_nowait({'op':'cooling','id':item['id'],'preset':item['preset']})
            elif action!='none':raise ValueError('Commande inconnue')
        return self.snapshot()
    def resolve_profile_job(self,job):
        if job['op']!='profile_step':return job
        with self.lock:
            order=[x for x in (self.cfg['cycle'] or list(self.known)) if x in self.known]
            if not order:raise ValueError('Aucun profil disponible dans le cycle')
            direction=job['direction']
            ident=order[(order.index(self.active)+direction)%len(order)] if self.active in order else order[0 if direction>0 else -1]
            return {'op':'profile','id':ident}
    def overlay(self,t):
        # Never change saved routes. Existing alarms/horaires remain authoritative.
        with self.lock:
            c=self.cfg
            if not c['enabled']:return None,255,False,False
            p=c['mappings'].get(self.active,{}).get(t['ip'],-1) if c['follow'] else -1
            return p,c['brightness'],self.white,c['mode']=='off'
    def rgb_override(self,idle,locked,settings,running):
        """None releases SDK control; 0 is black, 1..255 is fixed white."""
        with self.lock:
            c=self.cfg
            if not running or not c['enabled'] or not c['rgb_icue']:return None
            if c['mode']=='off' or c['brightness']==0:return 0
            if c['mode']=='auto' and c['rgb_icue_idle']:
                delay=settings.get('idle_seconds',0)
                if (locked and settings.get('lock_off')) or (delay>0 and idle>=delay):return 0
            return c['brightness'] if self.white else None
    def call(self,request):
        py=optional_python()
        # CREATE_NO_WINDOW avoids a console on every poll.
        r=subprocess.run([py,'-u',str(Path(__file__).with_name('profile_bridge.py'))],input=json.dumps(request),text=True,encoding='utf-8',capture_output=True,timeout=22,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode:raise RuntimeError((r.stderr.strip().splitlines() or ['Pont iCUE interrompu'])[-1][:250])
        return json.loads(r.stdout.strip().splitlines()[-1])
    def loop(self):
        next_read=0;next_scan=0
        while not self.stop.is_set():
            self.manage_mqtt()
            if not self.cfg['enabled'] or self.engine.demo:
                self.stop.wait(.5);continue
            now=time.monotonic()
            try:
                if now>=next_scan:
                    self.known=profiles();next_scan=now+2
                try:job=self.jobs.get_nowait()
                except queue.Empty:job=None
                if job and self.cfg['enabled']:
                    job=self.resolve_profile_job(job)
                    self.call(job);self.error='';self.white=False if job['op']=='profile' else self.white;next_read=0
                if now>=next_read:
                    next_read=now+2
                    r=self.call({'op':'read'});ident=r.get('id');self.known=r.get('profiles',self.known)
                    if ident and ident in self.known and self.cfg['enabled']:
                        if self.active!=ident:self.engine.log('Profil iCUE détecté : '+self.known[ident],'ICUE-PROFILE')
                        self.active=ident;self.confidence=r.get('confidence','');self.error=''
                    else:self.error='Profil actif non confirmé ; dernière ambiance conservée'
            except Exception as e:self.error=str(e);next_read=time.monotonic()+5
            self.stop.wait(.25)
    def manage_mqtt(self):
        with self.lock:mq=copy.deepcopy(self.cfg['mqtt']);enabled=self.cfg['enabled'] and mq['enabled'] and self.mqtt_endpoint and not self.engine.demo
        key=json.dumps(mq,sort_keys=True) if enabled else None
        if self.mqtt_proc and (key!=self.mqtt_key or self.mqtt_proc.poll() is not None):
            self.mqtt_proc.terminate() if self.mqtt_proc.poll() is None else None
            try:self.mqtt_proc.wait(2)
            except subprocess.TimeoutExpired:self.mqtt_proc.kill();self.mqtt_proc.wait()
            self.mqtt_proc=None;self.mqtt_retry=time.monotonic()+3;self.mqtt_status='MQTT arrêté / reconnexion'
        if not enabled:self.mqtt_status='Désactivé';return
        if self.mqtt_proc:return
        if time.monotonic()<self.mqtt_retry:return
        try:
            py=optional_python()
            # Keep credentials off command line and out of logs.
            self.mqtt_proc=subprocess.Popen([py,'-u',str(Path(__file__).with_name('mqtt_bridge.py'))],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.mqtt_proc.stdin.write(json.dumps({'mqtt':mq,**self.mqtt_endpoint})+'\n');self.mqtt_proc.stdin.close();self.mqtt_key=key;self.mqtt_status='Démarrage MQTT'
        except Exception as e:self.mqtt_status='MQTT indisponible : '+str(e);self.mqtt_retry=time.monotonic()+10
    def close(self):
        self.stop.set();self.thread.join(1)
        if self.mqtt_proc and self.mqtt_proc.poll() is None:
            self.mqtt_proc.terminate()
            try:self.mqtt_proc.wait(2)
            except subprocess.TimeoutExpired:self.mqtt_proc.kill()

