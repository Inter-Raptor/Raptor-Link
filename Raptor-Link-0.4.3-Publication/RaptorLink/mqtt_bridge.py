"""Optional MQTT worker. The broker password and local token enter via stdin only."""
import sys,json,time,hashlib,urllib.request,queue,threading

def decode_command(prefix, topic, payload, labels=None):
    """Decode the public, non-retained command topics; no I/O."""
    labels=labels or {};name=topic.removeprefix(prefix+'/');v=payload.strip()
    if not topic.startswith(prefix+'/'):return 'none',None
    if name=='power/set':return {'ON':'normal','OFF':'off'}.get(v.upper(),'none'),None
    if name=='brightness/set':
        b=int(v)
        if not 0<=b<=255:raise ValueError('Luminosité 0 à 255')
        return 'brightness',b
    if name=='mode/set':return 'mode',v.lower()
    if name=='profile/set':return 'profile',labels.get(v,v)
    if name=='cooling/set':return 'cooling',int(v)
    if name=='action/set':return v.lower(),None
    return 'none',None

def main():
    import paho.mqtt.client as mqtt
    cfg=json.loads(sys.stdin.readline());mq=cfg['mqtt'];prefix=mq['prefix'];url=cfg['url'];token=cfg['token']
    ident='raptor_'+hashlib.sha256(prefix.encode()).hexdigest()[:12];q=queue.Queue(64);connected=threading.Event();last_remote=None
    def api(path,body=None):
        req=urllib.request.Request(url+'/api/'+path,data=None if body is None else json.dumps(body).encode(),headers={'X-Aurora-Token':token,'Content-Type':'application/json'})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=3) as r:return json.load(r)
    def topic(name):return prefix+'/'+name
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=ident,clean_session=True)
    if mq['user']:client.username_pw_set(mq['user'],mq['password'])
    client.will_set(topic('availability'),'offline',qos=1,retain=True)
    def pub(name,value):client.publish(topic(name),str(value),qos=1,retain=True)
    def on_connect(c,u,flags,reason,properties):
        if reason.is_failure:
            try:api('mqtt-status',{'status':'Connexion MQTT refusée'})
            except Exception:pass
            return
        for name in ('power','brightness','mode','profile','action','cooling'):c.subscribe(topic(name+'/set'),qos=1)
        if mq['remote_topic']:c.subscribe(mq['remote_topic'],qos=1)
        c.subscribe('homeassistant/status');connected.set();pub('availability','online')
        try:api('mqtt-status',{'status':'MQTT connecté'})
        except Exception:pass
    def on_disconnect(*args):
        connected.clear()
        try:api('mqtt-status',{'status':'MQTT déconnecté / reconnexion'})
        except Exception:pass
    def on_message(c,u,m):
        if m.retain and m.topic!='homeassistant/status':return
        try:q.put_nowait((m.topic,m.payload.decode('utf-8')))
        except (queue.Full,UnicodeError):pass
    client.on_connect=on_connect;client.on_disconnect=on_disconnect;client.on_message=on_message
    client.reconnect_delay_set(1,30);client.connect_async(mq['host'],mq['port'],30);client.loop_start()
    previous=None;discovered=None;next_state=0;labels={}
    try:
        while True:
            now=time.monotonic()
            if now>=next_state:
                next_state=now+1
                try:s=api('controls')
                except Exception:break
                cc=s['config'];labels={n+' ['+i[:8]+']':i for i,n in s['profiles'].items()}
                mode=cc['mode'];b=cc['brightness'];active=next((k for k,v in labels.items() if v==s['active']),'Inconnu')
                signature=(tuple(labels),mq['discovery'])
                if connected.is_set() and signature!=discovered:
                    dev={'identifiers':[ident],'name':'Raptor Link','manufacturer':'Raptor Link'}
                    common={'device':dev,'availability_topic':topic('availability')}
                    configs={'light/wled':{'name':'Éclairage Raptor Link','unique_id':ident+'_wled','command_topic':topic('power/set'),'state_topic':topic('power/state'),'brightness_command_topic':topic('brightness/set'),'brightness_state_topic':topic('brightness/state'),'brightness_scale':255,'optimistic':False},'select/mode':{'name':'Mode éclairage','unique_id':ident+'_mode','command_topic':topic('mode/set'),'state_topic':topic('mode/state'),'options':['auto','force','off']},'select/profile':{'name':'Profil iCUE détecté','unique_id':ident+'_profile','command_topic':topic('profile/set'),'state_topic':topic('profile/state'),'options':['Inconnu']+list(labels)}}
                    for action,name in [('next','Profil iCUE suivant'),('previous','Profil iCUE précédent')]:
                        configs['button/'+action]={'name':name,'unique_id':ident+'_'+action,'command_topic':topic('action/set'),'payload_press':action}
                    for key,obj in configs.items():
                        typ,name=key.split('/');client.publish(f'homeassistant/{typ}/{ident}_{name}/config',json.dumps({**common,**obj}) if mq['discovery'] else '',qos=1,retain=True)
                    discovered=signature
                requested=bool(s.get('running_requested'));state=(mode,b,active,s['white'],requested)
                if connected.is_set() and state!=previous:
                    pub('mode/state',mode);pub('power/state','OFF' if mode=='off' or b==0 or not requested else 'ON');pub('brightness/state',b);pub('profile/state',active);pub('profile/id',s['active'] or '');previous=state
                elif not connected.is_set():previous=None;discovered=None
            try:t,v=q.get(timeout=.15)
            except queue.Empty:continue
            try:
                if t=='homeassistant/status':discovered=None;previous=None;continue
                if t==mq['remote_topic']:
                    obj=json.loads(v);action=obj.get('action');value=obj.get('action_level');cmd=mq['actions'].get(action,'none')
                    key=(action,value)
                    if last_remote and last_remote[0]==key and now-last_remote[1]<.35:continue
                    last_remote=(key,now)
                else:cmd,value=decode_command(prefix,t,v,labels)
                if cmd!='none':
                    reply=api('control',{'action':cmd,'value':value})
                    # HA light brightness command turns lights on, while a physical dial changes brightness only.
                    if t==topic('brightness/set') and int(value)>0 and reply['config']['mode']=='off':api('control',{'action':'normal'})
            except Exception:
                try:api('mqtt-status',{'status':'Commande MQTT refusée ou non disponible'})
                except Exception:pass
    finally:
        if connected.is_set():
            try:client.publish(topic('availability'),'offline',qos=1,retain=True).wait_for_publish(1)
            except Exception:pass
        client.disconnect();client.loop_stop()
if __name__=='__main__':main()
