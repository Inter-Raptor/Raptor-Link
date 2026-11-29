"""Disposable Corsair SDK bridge used by Raptor Link's watchdog."""
import ctypes as C
import json
import sys
import time
from cue_base import Cue,Device,Filter,Position,Color,check

class RgbOverride:
    """Own only RGB access, using the same API as the validated standalone test."""
    def __init__(self,dll):
        self.dll=dll;self.owned={};self.applied={};self.level=None;self.retry_at=0;self.errors={}
        for name,args in {'CorsairRequestControl':[C.c_char_p,C.c_int], 'CorsairReleaseControl':[C.c_char_p], 'CorsairSetLedColors':[C.c_char_p,C.c_int,C.POINTER(Color)]}.items():
            f=getattr(dll,name);f.argtypes=args;f.restype=C.c_int
    def apply(self,level,devices,now=None):
        now=time.monotonic() if now is None else now
        if level!=self.level:self.level=level;self.retry_at=0;self.errors={}
        if now<self.retry_at:return self.status()
        wanted={d['id']:tuple(dict.fromkeys(p['id'] for p in d['positions'])) for d in devices if d['id'] and d['positions']} if level is not None else {}
        errors={}
        for ident in list(self.owned):
            if ident not in wanted:
                code=self.dll.CorsairReleaseControl(ident.encode())
                if code:errors[ident]='Restitution SDK '+str(code)
                else:self.owned.pop(ident,None);self.applied.pop(ident,None)
        for ident,ids in wanted.items():
            if ident not in self.owned:
                code=self.dll.CorsairRequestControl(ident.encode(),1)
                if code:errors[ident]='Prise de contrôle SDK '+str(code);continue
                self.owned[ident]=True
            signature=(level,ids)
            if self.applied.get(ident)==signature:continue
            colors=(Color*len(ids))(*(Color(i,level,level,level,255) for i in ids))
            code=self.dll.CorsairSetLedColors(ident.encode(),len(colors),colors)
            if code:errors[ident]='Envoi SDK '+str(code)
            else:self.applied[ident]=signature
        self.errors=errors;self.retry_at=now+2 if errors else 0
        return self.status()
    def status(self):
        return {'level':self.level,'owned':len(self.owned),'applied':len(self.applied),'errors':dict(self.errors)}
    def close(self):
        for ident in list(self.owned):
            try:self.dll.CorsairReleaseControl(ident.encode())
            except Exception:pass
        self.owned.clear();self.applied.clear()

class GenericCue(Cue):
    def scan(self):
        ds,n=(Device*64)(),C.c_int()
        check(self.dll.CorsairGetDevices(C.byref(Filter(-1)),64,ds,C.byref(n)))
        out=[]
        for d in ds[:n.value]:
            try:
                ps,np=(Position*512)(),C.c_int()
                check(self.dll.CorsairGetLedPositions(d.id,512,ps,C.byref(np)))
                out.append({'id':d.id.decode(errors='replace'),'model':d.model.decode(errors='replace'),'serial':d.serial.decode(errors='replace'),'type':d.type,
                            'positions':[{'id':p.id,'x':p.x,'y':p.y,'group':p.id>>16} for p in ps[:np.value]]})
            except RuntimeError:
                continue
        return out
    def read_device(self,d):
        cols=(Color*len(d['positions']))()
        for c,p in zip(cols,d['positions']):c.id=p['id']
        check(self.dll.CorsairGetLedColors(d['id'].encode(),len(cols),cols))
        return {str(c.id):[c.r,c.g,c.b] for c in cols}

def emit(data):
    sys.stdout.write(json.dumps(data,separators=(',',':'))+'\n');sys.stdout.flush()

def main():
    cue=None;devices=[];rgb=None
    for line in sys.stdin:
        try:
            req=json.loads(line);required=set(req.get('required',[]))
            if cue is None:cue=GenericCue()
            if not cue.connected.is_set():
                if rgb is not None:rgb.close();rgb=None
                devices=[]
                emit({'ok':False,'fatal':False,'devices':[],'colors':{},'error':'iCUE non connecté'})
                continue
            if req.get('scan') or not devices:devices=cue.scan()
            level=req.get('rgb_override');rgb_status={}
            if level is not None or rgb is not None:
                if rgb is None:rgb=RgbOverride(cue.dll)
                rgb_status=rgb.apply(level,devices)
            colors={}
            for d in devices:
                if d['id'] in required:colors[d['id']]=cue.read_device(d)
            emit({'ok':True,'devices':devices,'colors':colors,'error':'','rgb_override':rgb_status})
        except Exception as e:
            emit({'ok':False,'fatal':True,'devices':[],'colors':{},'error':str(e)})
            if rgb is not None:rgb.close();rgb=None
            if cue is not None:
                try:cue.close()
                except Exception:pass
            cue=None;devices=[]
    if rgb is not None:rgb.close()
    if cue is not None:
        try:cue.close()
        except Exception:pass

if __name__=='__main__':main()
