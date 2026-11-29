'use strict';
const $=id=>document.getElementById(id);
let token=location.hash.slice(1)||sessionStorage.getItem('auroraToken')||'';
if(token){sessionStorage.setItem('auroraToken',token);history.replaceState(null,'',location.pathname);}
document.title='Raptor Link · '+location.port;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const opt=(arr,v)=>arr.map(([k,n])=>`<option value="${esc(k)}" ${String(k)===String(v)?'selected':''}>${esc(n)}</option>`).join('');
async function api(path,body){const r=await fetch('/api/'+path,{method:body===undefined?'GET':'POST',headers:{'X-Aurora-Token':token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j;}
let controls,config,state,selected='',pending=null,busy=false,polling=false,loadBusy=false,noticeTimer,rowsSig='',profileSig='',generation=0;
const lists={},listState={},draftKinds={};
let brightPending=null,brightSending=false,brightTimer=null;
function queueBrightness(value,immediate=false){
 brightPending=Number(value);$('brightness-value').textContent=Math.round(brightPending/255*100)+' %';generation++;
 if(immediate){clearTimeout(brightTimer);brightTimer=null;flushBrightness();}
 else if(brightTimer===null&&!brightSending)brightTimer=setTimeout(()=>{brightTimer=null;flushBrightness();},100);
}
async function flushBrightness(){
 if(brightSending||brightPending===null)return;
 if(busy){brightTimer=setTimeout(()=>{brightTimer=null;flushBrightness();},100);return;}
 brightSending=true;const value=brightPending;brightPending=null;generation++;
 try{await api('control',{action:'brightness',value});if(controls)controls.config.brightness=value;}catch(e){notice(e.message,true);}finally{brightSending=false;generation++;if(brightPending!==null){clearTimeout(brightTimer);brightTimer=setTimeout(()=>{brightTimer=null;flushBrightness();},100);}else render();}
}
function notice(text,error=false){$('notice').hidden=false;$('notice').textContent=text;$('notice').classList.toggle('error',error);clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>$('notice').hidden=true,error?15000:4500);}
function run(fn){return async(...args)=>{if(busy)return;busy=true;generation++;try{await fn(...args);}catch(e){notice(e.message,true);}finally{busy=false;generation++;render();}};}
function profileName(id){let n=controls.profiles[id]||'Profil inconnu';return Object.values(controls.profiles).filter(x=>x===n).length>1?n+' ['+id.slice(0,8)+']':n;}
function devices(){return (state?.devices||[]).filter(d=>(d.provider||'icue')==='icue');}
function rowKey(ip){return selected+'|'+ip;}
function kind(t,v){return draftKinds[rowKey(t.ip)]||(v&&typeof v==='object'?'sync':v>0?'preset':v===0?'off':'advanced');}
let dismissedUpdate="";
function renderUpdate(){const u=state?.app?.update;const show=!!(u?.available&&!u.prerelease&&u.version!==dismissedUpdate&&config?.settings?.check_updates!==false);$("update-banner").hidden=!show;if(show)$("update-title").textContent="Raptor Link "+u.version+" est disponible !";}
$("update-open").onclick=run(()=>api("open-update",{}));
$("update-later").onclick=()=>{dismissedUpdate=state?.app?.update?.version||"";renderUpdate();};
function render(force=false){if(!controls||!config)return;const c=controls.config,active=controls.active;renderUpdate();
 if(!controls.profiles[selected])selected=active&&controls.profiles[active]?active:Object.keys(controls.profiles)[0]||'';
 const ps=JSON.stringify([controls.profiles,selected]);if(force||ps!==profileSig){profileSig=ps;$('profile').innerHTML=selected?opt(Object.keys(controls.profiles).map(i=>[i,profileName(i)]),selected):'<option value="">Aucun profil détecté</option>';$('profile').value=selected;}
 $('profile').disabled=!selected||busy;$('enable').hidden=c.enabled&&c.follow;$('enable').disabled=busy;
 $('active-name').textContent='Profil actif : '+(active?profileName(active):'non confirmé');$('profile-state').textContent=pending?'Changement demandé…':!c.enabled?'Suivi désactivé':controls.error?'À vérifier':active?'iCUE connecté':'En attente d’iCUE';
 $('profile-hint').textContent=controls.error||(!c.enabled||!c.follow?'Activez le suivi pour appliquer les associations automatiquement.':pending?'En attente de confirmation d’iCUE.':'Les WLED suivent automatiquement le profil iCUE.');
 for(const el of document.querySelectorAll('[data-mode]')){el.classList.toggle('selected',el.dataset.mode===c.mode&&c.enabled);el.disabled=busy||!c.enabled;}
 $('white').classList.toggle('selected',controls.white&&c.enabled&&c.mode!=='off');$('normal').classList.toggle('selected',!controls.white&&c.enabled&&c.mode!=='off');$('white').disabled=$('normal').disabled=$('brightness').disabled=!c.enabled||busy;
 if(!brightSending&&brightPending===null&&document.activeElement!==$('brightness')){$('brightness').value=c.brightness;$('brightness-value').textContent=Math.round(c.brightness/255*100)+' %';}
 $('idle-info').textContent=c.mode==='force'?'Inactivité ignorée':c.mode==='off'?'Éclairage arrêté':config.settings.idle_seconds?'Après '+config.settings.idle_seconds+' s d’inactivité':'Inactivité désactivée';$('engine-state').textContent=state?.status||'';
 $('lights-sub').textContent=selected?'Réglages pour « '+profileName(selected)+' »':'Sélectionnez un profil iCUE.';
 const mapping=c.mappings[selected]||{},ds=devices();const sig=JSON.stringify([selected,config.targets,mapping,draftKinds,lists,listState,ds.map(d=>[d.id,d.model,d.serial]),busy]);
 if(force||sig!==rowsSig){rowsSig=sig;$('lights-list').innerHTML=config.targets.length?config.targets.map(t=>{const v=mapping[t.ip]??-1,k=kind(t,v),key=esc(t.ip),disabled=(!selected||busy)?'disabled':'';
 let detail='<span class="subtle">'+(k==='off'?'Cet éclairage reste éteint.':t.routes?.length?'Les associations avancées sont conservées.':'Aucun pilotage pour ce profil.')+'</span>';
 if(k==='preset'){const ps=lists[t.ip]||{},entries=[['','Choisir un preset…'],...Object.entries(ps).sort((a,b)=>Number(a[0])-Number(b[0])).map(([i,n])=>[i,n])];if(v>0&&!Object.hasOwn(ps,v))entries.push([v,'Preset n° '+v+' (liste indisponible)']);detail=`<label>Preset WLED<select data-preset="${key}" ${disabled}>${opt(entries,v>0?v:'')}</select></label>${listState[t.ip]==='error'?'<small class="warning">WLED inaccessible</small>':listState[t.ip]==='loading'?'<small>Lecture des presets…</small>':''}`;}
 if(k==='sync'){const sel=v&&typeof v==='object'?v.device:'',entries=[['','Choisir un périphérique…'],...ds.map(d=>[d.id,d.model||d.id])];if(sel&&!ds.some(d=>d.id===sel))entries.push([sel,(v.model||sel)+' (indisponible)']);detail=`<label>Périphérique iCUE<select data-source="${key}" ${disabled}>${opt(entries,sel)}</select></label>`;}
 return `<article class="light"><div class="light-name"><strong>${esc(t.name)}</strong><small>${key} · ${esc(t.count)} LED${t.enabled?'':' · désactivé'}</small>${listState[t.ip]==='error'?'<small class="warning">Hors ligne / HTTP inaccessible</small>':''}</div><label>Éclairage<select data-kind="${key}" ${disabled}>${opt([['preset','Preset WLED'],['sync','Synchronisation iCUE'],['off','Éteint'],['advanced',t.routes?.length?'Associations avancées':'Ne pas modifier']],k)}</select></label><div class="detail">${detail}</div></article>`;}).join(''):'<div class="empty">Ajoutez votre premier WLED pour commencer.</div>';}
}
async function refresh(force=false){if(polling||busy||brightSending||brightPending!==null)return;polling=true;try{const old=controls?.active,revision=generation;const fresh=await Promise.all([api('controls'),api('config'),api('state')]);if(busy||revision!==generation)return;[controls,config,state]=fresh;if(pending){if(controls.active===pending.id){selected=pending.id;pending=null;}else if(Date.now()>pending.until){pending=null;notice('Le changement de profil n’a pas été confirmé par iCUE.',true);selected=controls.active||selected;}}else if(controls.active&&controls.active!==old){selected=controls.active;}
 render(force);if(config.targets.some(t=>!listState[t.ip]))loadPresets().catch(e=>notice(e.message,true));}catch(e){notice('Connexion Raptor Link : '+e.message,true);}finally{polling=false;}}
async function loadPresets(force=false){if(loadBusy||!config)return;loadBusy=true;const targets=config.targets.filter(t=>force||!listState[t.ip]);targets.forEach(t=>listState[t.ip]='loading');render();let i=0;try{await Promise.all(Array.from({length:Math.min(4,targets.length)},async()=>{while(i<targets.length){const t=targets[i++];try{lists[t.ip]=(await api('presets',{ip:t.ip})).presets||{};listState[t.ip]='ok';}catch{listState[t.ip]='error';}}}));}finally{loadBusy=false;render();}}
async function mapping(ip,v){if(!selected)throw Error('Choisissez un profil iCUE.');controls=await api('controls-mapping',{profile:selected,ip,value:v});delete draftKinds[rowKey(ip)];notice('Enregistré pour '+profileName(selected));}
async function cmd(action,value){controls=await api('control',{action,value});}
$('profile').onchange=run(async e=>{const id=e.target.value;if(!id)return;selected=id;if(controls.config.enabled){pending={id,until:Date.now()+25000};try{await cmd('profile',id);}catch(e){pending=null;selected=controls.active||id;throw e;}}});
$('enable').onclick=run(async()=>{controls=await api('controls-associations',{follow:true});if(selected&&selected!==controls.active){pending={id:selected,until:Date.now()+25000};try{await cmd('profile',selected);}catch(e){pending=null;throw e;}}notice('Suivi automatique activé.');});
$('refresh').onclick=async()=>{await refresh(true);await loadPresets(true);};
for(const el of document.querySelectorAll('[data-mode]'))el.onclick=run(()=>cmd('mode',el.dataset.mode));
$('white').onclick=run(()=>cmd('white'));$('normal').onclick=run(()=>cmd('normal'));$('brightness').oninput=e=>queueBrightness(e.target.value);$('brightness').onchange=e=>queueBrightness(e.target.value,true);
$('lights-list').addEventListener('change',run(async e=>{const d=e.target.dataset;if(d.kind){const k=e.target.value;if(k==='off'||k==='advanced')await mapping(d.kind,k==='off'?0:-1);else draftKinds[rowKey(d.kind)]=k;}
 if(d.preset&&e.target.value)await mapping(d.preset,Number(e.target.value));if(d.source&&e.target.value){const x=devices().find(d=>d.id===e.target.value);if(!x)throw Error('Périphérique indisponible.');await mapping(d.source,{type:'icue',device:x.id,model:x.model||'',serial:x.serial||''});}}));
$('advanced').onclick=run(async()=>{await api('controls-ui',{mode:'advanced'});location.assign('/advanced');});
$('add').onclick=()=>{$('add-error').textContent='';$('add-dialog').showModal();};
async function addLight(ip){if(!ip.trim())throw Error('Adresse IP requise.');config=await api('profile-add-light',{ip:ip.trim()});$('add-dialog').close();notice('Éclairage ajouté.');await loadPresets();}
$('add-ip').onclick=run(()=>addLight($('ip').value));$('discover').onclick=run(async()=>{$('found').textContent='Recherche…';try{const r=await api('discover',{}),found=r.filter(x=>!config.targets.some(t=>t.ip===x.ip));$('found').innerHTML=found.length?found.map(x=>`<button data-ip="${esc(x.ip)}">${esc(x.name)} · ${esc(x.ip)}</button>`).join(''):'Aucun nouveau WLED détecté.';}catch(e){$('found').textContent=e.message;}});$('found').addEventListener('click',run(e=>e.target.dataset.ip?addLight(e.target.dataset.ip):undefined));
$('settings').onclick=$('idle-settings').onclick=()=>{if(!controls||!config)return;$('win-startup').checked=!!config.settings.startup;$('win-minimized').checked=config.settings.startup_minimized!==false;const mq=controls.config.mqtt||{},prefix=mq.prefix||'raptor-link';$('mqtt-simple-status').textContent=controls.mqtt_status||'MQTT désactivé';for(const k of ['action','power','brightness'])$('mqtt-simple-'+k).textContent=prefix+'/'+k+'/set';const s=config.settings.idle_seconds;const unit=s%60===0?60:1;$('idle-unit').value=String(unit);$('idle').value=s/unit;$('idle-targets').innerHTML=config.targets.map(t=>`<label class="check"><input type="checkbox" data-idle-ip="${esc(t.ip)}" ${t.idle_seconds!==0?'checked':''}> ${esc(t.name)}</label>`).join('')||'<small>Aucun WLED enregistré.</small>';$('lock-off').checked=config.settings.lock_off;$('rgb').checked=controls.config.rgb_icue;$('rgb-idle').checked=controls.config.rgb_icue_idle;$('settings-dialog').showModal();};
$('save-settings').onclick=run(async()=>{const seconds=Number($('idle').value)*Number($('idle-unit').value);if(!Number.isInteger(seconds)||seconds<0||seconds>86400)throw Error('Délai invalide (0 à 86400 secondes).');const targets=Object.fromEntries(Array.from(document.querySelectorAll('[data-idle-ip]'),el=>[el.dataset.idleIp,el.checked]));config=await api('simple-idle',{seconds,targets,lock_off:$('lock-off').checked});controls=await api('controls-rgb-options',{rgb_icue:$('rgb').checked||$('rgb-idle').checked,rgb_icue_idle:$('rgb-idle').checked});config=await api('startup-options',{startup:$('win-startup').checked,startup_minimized:$('win-minimized').checked});$('settings-dialog').close();notice('Réglages enregistrés.');});
$('disable-follow').onclick=run(async()=>{controls=await api('controls-associations',{follow:false});$('settings-dialog').close();notice('Suivi désactivé. Les associations avancées reprennent.');});
api('window-ready',{}).catch(()=>{});refresh(true);setInterval(()=>refresh(),1500);
