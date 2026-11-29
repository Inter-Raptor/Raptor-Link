"""Experimental local iCUE Automation connector. No Corsair plugin is loaded.
Runs under the private bundled Python + PySide6, or the portable fallback venv.
"""
import json, sys, os, time, uuid
from pathlib import Path
# Reuse the read-only, hardware-tested diagnostic transport.
from profile_probe import profiles, Diagnostic, candidate, worker

def main():
    if len(sys.argv)==5 and sys.argv[1]=='--worker':
        return worker(sys.argv[2],sys.argv[3],sys.argv[4])
    from PySide6.QtCore import QCoreApplication,QUrl,QMetaObject,QEventLoop,QTimer
    from PySide6.QtRemoteObjects import QRemoteObjectNode
    app=QCoreApplication([sys.argv[0]])
    request=json.loads(sys.stdin.readline()); op=request['op']; known=profiles()
    if op=='read':
        r=Diagnostic(app,known,lambda s: print(s,file=sys.stderr)).run('read','GetActiveProfile()')
        ident,reason=candidate(r,known)
        result={'id':ident,'profiles':known,'confidence':reason}
    else:
        ident=str(uuid.UUID(request['id']))
        if op=='profile':
            if ident not in known:raise ValueError('Profil iCUE introuvable')
            signature='ActivateProfile(QString)';args=['{'+ident+'}']
        elif op=='cooling':
            preset=str(uuid.UUID(request['preset']));signature='ActivateCoolingPreset(QString,QString)';args=['{'+ident+'}','{'+preset+'}']
        else:raise ValueError('Commande inconnue')
        node=QRemoteObjectNode();node.connectToNode(QUrl('local:corsair_automation_sdk'));replica=node.acquireDynamic('AutomationSdkIpc')
        if not replica.waitForSource(5000):raise RuntimeError('iCUE indisponible')
        meta=replica.metaObject();idx=meta.indexOfMethod(signature)
        if idx<meta.methodOffset() or meta.method(idx).typeName()!='QRemoteObjectPendingCall':raise RuntimeError('Interface iCUE incompatible')
        pending=replica.sendWithReply(QMetaObject.Call.InvokeMetaMethod,idx,args)
        if not pending.waitForFinished(6000) or not str(pending.error()).endswith('NoError'):raise RuntimeError('Commande iCUE non confirmee')
        result={'sent':True,'id':ident} # protocol acknowledgement, not actual state
        loop=QEventLoop();QTimer.singleShot(100,loop.quit);loop.exec()
    print(json.dumps(result,ensure_ascii=True),flush=True);return 0

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print(str(e),file=sys.stderr);sys.exit(1)
