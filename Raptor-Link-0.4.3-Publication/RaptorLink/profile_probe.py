"""Diagnostic local, lecture seule. Aucun appel Activate*, aucun fichier iCUE modifie.
Utilise un relais prive et temporaire uniquement pour notre propre connexion QtRO.
"""
import os
import sys
import time
import uuid
import re
import struct
import json
import subprocess
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter

METHODS = {'GetActiveProfile()', 'GetCoolingDevices()', 'GetSensors()', 'GetCoolingPresets(QString)'}


def profiles():
    root = Path(os.environ.get('APPDATA', '')) / 'Corsair'
    for folder in (root / 'CUE5' / 'profiles', root / 'CUE4' / 'profiles'):
        found = {}
        for path in sorted(folder.glob('*.cueprofiledata')):
            try:
                stack = []
                name = ident = None
                for event, elem in ET.iterparse(path, events=('start', 'end')):
                    tag = elem.tag.rsplit('}', 1)[-1]
                    if event == 'start':
                        stack.append(tag)
                        continue
                    if len(stack) <= 3 and len(stack) >= 2 and stack[-2] == 'profile':
                        if tag == 'id': ident = (elem.text or '').strip()
                        if tag == 'name': name = (elem.text or '').strip()
                    stack.pop()
                    elem.clear()
                    if ident and name:
                        found[str(uuid.UUID(ident))] = name
                        break
            except (OSError, ValueError, ET.ParseError):
                continue
        if found:
            return found
    return {}


def matches(data, known):
    low = data.lower()
    result = []
    for ident in known:
        u = uuid.UUID(ident)
        forms = {'ASCII': ident.encode(), 'UTF16BE': ident.encode('utf-16-be'),
                 'UTF16LE': ident.encode('utf-16-le'), 'UUID-BE': u.bytes, 'UUID-LE': u.bytes_le}
        enc = [k for k, v in forms.items() if v in (low if k.startswith(('ASCII','UTF')) else data)]
        if enc:
            result.append((ident, '+'.join(enc)))
    return result


def cooling_devices():
    # Optional: existing Stream Deck configurations are used only as a list
    # of known IDs for comparison, never to send commands through Stream Deck.
    root = Path(os.environ.get('APPDATA', '')) / 'Elgato' / 'StreamDeck'
    found = {}
    def walk(v):
        if isinstance(v, dict):
            if v.get('UUID') == 'com.corsair.icue.cooling':
                settings = v.get('Settings') or {}
                if isinstance(settings, dict):
                    for c in settings.get('configurations') or []:
                        if not isinstance(c, dict): continue
                        d = c.get('device') or {}
                        if isinstance(d, dict) and isinstance(d.get('id'), str):
                            try: found[d['id']] = str(d.get('name', '')) if uuid.UUID(d['id']) else ''
                            except ValueError: pass
            for child in v.values(): walk(child)
        elif isinstance(v, list):
            for child in v: walk(child)
    for folder in root.glob('Profiles*'):
        for path in folder.rglob('manifest.json'):
            try:
                if path.stat().st_size <= 8_000_000:
                    walk(json.loads(path.read_text(encoding='utf-8-sig')))
            except (OSError, ValueError, TypeError, RecursionError): pass
    return found


def diagnostic_strings(payload):
    # Read candidate length-prefixed QStrings without decoding proprietary
    # types. Restrict report to hardware labels and UUIDs, not arbitrary text.
    tokens = ('corsair', 'icue', 'fan', 'pump', 'ventil', 'pompe', 'temp', 'cool',
              'liquid', 'refroid', 'rpm', 'tr/min', 'silent', 'quiet', 'silenc',
              'balanced', 'quilibr', 'extreme', 'extrême', 'cpu', 'gpu', 'battery', 'batterie')
    out = []
    for i in range(max(0,len(payload)-4)):
        n = struct.unpack_from('>I', payload, i)[0]
        if n < 4 or n > 300 or n % 2 or i+4+n > len(payload): continue
        try: v = payload[i+4:i+4+n].decode('utf-16-be')
        except UnicodeError: continue
        if not v.isprintable(): continue
        if any(t in v.casefold() for t in tokens) or re.fullmatch(r'\{?[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}?',v):
            out.append((i,v))
        if len(out)>=150: break
    return out


class Frames:
    def __init__(self):
        self.buffer = bytearray()
        self.failed = False

    def feed(self, chunk):
        if self.failed: return []
        self.buffer.extend(chunk)
        output = []
        while len(self.buffer) >= 4:
            n = struct.unpack_from('>I', self.buffer)[0]
            if not 2 <= n <= 16 * 1024 * 1024:
                self.failed = True
                self.buffer.clear()
                break
            if len(self.buffer) < 4+n: break
            output.append(bytes(self.buffer[4:4+n]))
            del self.buffer[:4+n]
        return output


def object_packet(body):
    kind = struct.unpack_from('>H', body)[0]
    if len(body) < 6 or kind == 9: return kind, '', b''
    n = struct.unpack_from('>I', body, 2)[0]
    if n > len(body)-6 or n % 2: return kind, '', b''
    return kind, body[6:6+n].decode('utf-16-be', 'replace'), body[6+n:]


def worker(pipe, mode, argument=''):
    from PySide6.QtCore import QCoreApplication, QUrl, QMetaObject, QEventLoop, QTimer, qVersion
    from PySide6.QtRemoteObjects import QRemoteObjectNode
    app = QCoreApplication([sys.argv[0]])
    node = QRemoteObjectNode()
    node.connectToNode(QUrl('local:' + pipe))
    replica = node.acquireDynamic('AutomationSdkIpc')
    if not replica.waitForSource(6000):
        print('Objet non initialise :', replica.state(), flush=True)
        return 2
    print('Qt', qVersion(), '| connexion :', replica.state(), flush=True)
    meta = replica.metaObject()
    if mode == 'listen':
        # Do not call notifyAppId: no impersonation of the Corsair plugin.
        for i in range(meta.methodOffset(), meta.methodCount()):
            m = meta.method(i)
            if 'notification' in bytes(m.methodSignature()).decode().lower():
                print('Notification :', bytes(m.methodSignature()).decode(), 'index local', i, 'offset', meta.methodOffset(), flush=True)
        loop = QEventLoop()
        QTimer.singleShot(38000, loop.quit)
        loop.exec()
        return 0
    if mode not in METHODS: return 3
    i = meta.indexOfMethod(mode)
    if i < meta.methodOffset():
        print('Methode absente', mode, flush=True)
        return 4
    if meta.method(i).typeName() != 'QRemoteObjectPendingCall':
        print('Type de retour inattendu', flush=True)
        return 5
    args = [argument] if mode == 'GetCoolingPresets(QString)' else []
    print('Lecture', mode, flush=True)
    pending = replica.sendWithReply(QMetaObject.Call.InvokeMetaMethod, i, args)
    print('Reponse recue :', pending.waitForFinished(6000), '|', pending.error(), flush=True)
    # Important: do not call returnValue() for unknown Corsair metatypes.
    return 0


class Diagnostic:
    def __init__(self, app, known, log):
        self.app, self.known, self.log = app, known, log

    def run(self, label, mode, arg=''):
        from PySide6.QtNetwork import QLocalServer, QLocalSocket
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        name = 'RaptorLinkDiag-' + uuid.uuid4().hex
        if not server.listen(name):
            self.log('Relais local impossible : ' + server.errorString())
            return {"replies": [], "raw": [], "ok": False}
        self.log('\n=== ' + label + ' ===')
        peers = []
        replies = []
        counts = Counter()
        notices = Counter()
        raw = bytearray()
        raw_limit = 8 * 1024 * 1024
        raw_events = []
        started = time.monotonic()

        def accept():
            while server.hasPendingConnections():
                client = server.nextPendingConnection()
                upstream = QLocalSocket(server)
                frames = Frames()
                queued = bytearray()
                peers.append((client, upstream))

                def to_server(c=client, u=upstream, q=queued):
                    data = bytes(c.readAll())
                    if u.state() == QLocalSocket.LocalSocketState.ConnectedState:
                        if data: u.write(data)
                    else:
                        q.extend(data)
                        if len(q) > 1024*1024: c.abort(); u.abort()

                def ready(c=client, u=upstream, q=queued):
                    if q: u.write(bytes(q)); q.clear()
                    to_server(c,u,q)

                def to_client(c=client, u=upstream, f=frames):
                    data = bytes(u.readAll())
                    # Forward unchanged before any optional analysis.
                    if data and c.state() == QLocalSocket.LocalSocketState.ConnectedState:
                        c.write(data)
                    before = len(raw)
                    if before < raw_limit:
                        raw.extend(data[:raw_limit-before])
                        # Keep a small overlap so UUIDs split across reads are found.
                        window = bytes(raw[max(0,before-80):])
                        if window:
                            found_raw = matches(window, self.known)
                            ids_raw = tuple(x[0] for x in found_raw)
                            if ids_raw and (not raw_events or raw_events[-1][1] != ids_raw):
                                raw_events.append((round(time.monotonic()-started,2), ids_raw))
                                self.log('FLUX BRUT +%.2fs : profils candidats = %s' % (raw_events[-1][0], found_raw))
                    for body in f.feed(data):
                        k, obj, payload = object_packet(body)
                        counts[k] += 1
                        if obj != 'AutomationSdkIpc': continue
                        if k == 7 and len(payload) >= 4:
                            # Exactly one read call per worker. Only the reply packet
                            # can be evidence for GetActiveProfile; never init data.
                            found = matches(payload[4:], self.known)
                            ids = [x[0] for x in found]
                            replies.append(ids)
                            self.log(f'REPONSE +{time.monotonic()-started:.1f}s : {len(payload)-4} octets ; profils connus = {found}')
                            # Identify serialized Qt type names, not arbitrary private data.
                            names = sorted(set(re.findall(rb'AuSdk[A-Za-z0-9_]{2,64}', payload)))
                            if names: self.log('Types : ' + ', '.join(x.decode() for x in names))
                            if mode != 'GetActiveProfile()':
                                self.log('Champs QString candidats (offset, valeur) : ' + repr(diagnostic_strings(payload[4:])))
                        elif k == 6 and len(payload) >= 8:
                            call, idx = struct.unpack_from('>ii', payload)
                            found = matches(payload[8:], self.known)
                            notices[(call, idx)] += 1
                            if found:
                                self.log(f'SIGNAL +{time.monotonic()-started:.1f}s : index={idx} call={call} profils={found}')
                    if f.failed and not counts.get('framing_error'):
                        counts['framing_error'] += 1
                        self.log('Format de trame non reconnu (relais reste transparent).')

                client.readyRead.connect(to_server)
                upstream.readyRead.connect(to_client)
                upstream.connected.connect(ready)
                client.disconnected.connect(upstream.abort)
                upstream.disconnected.connect(lambda c=client: c.disconnectFromServer())
                upstream.errorOccurred.connect(lambda _e,u=upstream: self.log('Connexion Corsair : ' + u.errorString()))
                upstream.connectToServer('corsair_automation_sdk')
                to_server()

        server.newConnection.connect(accept)
        with tempfile.TemporaryFile(mode='w+b') as out:
            proc = subprocess.Popen([sys.executable, '-u', str(Path(__file__).resolve()), '--worker', name, mode, arg], stdout=out, stderr=subprocess.STDOUT, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            timeout = 48 if mode == 'listen' else 17
            try:
                while proc.poll() is None and time.monotonic()-started < timeout:
                    self.app.processEvents()
                    time.sleep(.01)
                if proc.poll() is None:
                    proc.kill()
                    self.log('Delai depasse : processus de test termine.')
                proc.wait(timeout=3)
                for _ in range(10): self.app.processEvents(); time.sleep(.01)
                out.seek(0)
                worker_output = out.read().decode('utf-8', 'replace').strip()
                self.log(worker_output)
                self.log('Code de sortie : ' + str(proc.returncode))
            finally:
                if proc.poll() is None: proc.kill(); proc.wait()
                server.close()
                for c,u in peers: c.abort(); u.abort()
                self.app.processEvents()
        self.log('Paquets recus (type: nombre) : ' + str(dict(counts)))
        self.log('Signaux recus (appel, index: nombre) : ' + str(dict(notices)))
        found_raw = matches(bytes(raw), self.known)
        self.log('Flux brut : %d octets captures (limite %d)' % (len(raw), raw_limit))
        self.log('Premiers octets (12 maximum) : ' + bytes(raw[:12]).hex(' '))
        self.log('Identifiants connus dans le flux brut : ' + repr(found_raw))
        self.log('Occurrences du nom de type AuSdkProfile : ' + str(raw.count(b'AuSdkProfile')))
        self.log('Chronologie des candidats bruts : ' + repr(raw_events[:100]))
        if mode not in ('listen', 'GetActiveProfile()'):
            self.log('Champs QString candidats du flux brut : ' + repr(diagnostic_strings(bytes(raw[:262144]))))
        return {'replies': replies, 'raw': [x[0] for x in found_raw],
                'ok': proc.returncode == 0 and 'Reponse recue : True | Error.NoError' in worker_output}


def candidate(result, known):
    if not result.get('ok'):
        return None, 'lecture non confirmee'
    replies = result.get('replies', [])
    if len(replies) == 1 and len(replies[0]) == 1 and replies[0][0] in known:
        return replies[0][0], 'reponse identifiee'
    raw = result.get('raw', [])
    if len(raw) == 1 and raw[0] in known:
        return raw[0], 'candidat du flux brut'
    return None, 'aucun identifiant unique'


def watch(diagnostic, known, log, duration=40, interval=2, clock=time.monotonic, sleep=time.sleep):
    start = clock()
    last = None
    changes = 0
    successful = 0
    n = 0
    while clock() - start < duration:
        tick = clock()
        n += 1
        remaining = max(0, duration - (tick - start))
        log(f'[{remaining:04.1f}s restantes] Lecture {n} en cours...')
        try:
            result = diagnostic.run(f'Lecture {n}', 'GetActiveProfile()')
            ident, reason = candidate(result, known)
        except Exception as exc:
            ident, reason = None, f'erreur : {exc!r}'
        elapsed = clock() - start
        if ident is not None:
            successful += 1
            changed = last is not None and ident != last
            if changed: changes += 1
            tag = 'CHANGEMENT DETECTE' if changed else 'Profil candidat'
            log(f'  +{elapsed:.1f}s | {tag} : {known[ident]} [{ident[:8]}] ({reason})')
            last = ident
        else:
            log(f'  +{elapsed:.1f}s | Profil inconnu ({reason})')
        delay = min(max(0, interval - (clock()-tick)), max(0, duration - (clock()-start)))
        if delay: sleep(delay)
    log(f'FIN : {clock()-start:.1f}s, {successful}/{n} lectures uniques, {changes} changement(s) candidat(s).')
    log('Comparer les noms et identifiants affiches aux changements effectues dans iCUE. Les candidats bruts ne prouvent pas a eux seuls le type exact de reponse.')
    return successful, changes


def main():
    if sys.platform != 'win32':
        print('Ce test est destine a Windows avec iCUE ouvert.'); return 2
    from PySide6.QtCore import QCoreApplication, qVersion
    app = QCoreApplication([sys.argv[0]])
    known = profiles()
    report = Path(__file__).resolve().with_name('Rapport-Raptor-Link-iCUE-V3.txt')
    with report.open('w', encoding='utf-8') as fp:
        def detail(s):
            fp.write(str(s)+'\n'); fp.flush()
        def log(s):
            print(s, flush=True)
            detail(s)
        log('RAPTOR LINK - Diagnostic iCUE V3 | lecture seule | Qt ' + qVersion())
        log('Profils locaux :')
        for ident, name in known.items(): log(f'  {name} [{ident[:8]}] | {ident}')
        if not known:
            log('Aucun profil local reconnu. Rapport : ' + str(report)); return 2
        log('Laisse iCUE ouvert. Ferme Stream Deck et Raptor Link.')
        log('Pendant 40 secondes, change plusieurs fois de profil dans iCUE (attends 5 secondes entre chaque changement).')
        log('Les noms identiques sont distingues par les 8 premiers caracteres de leur identifiant.')
        log('Le programme ne change aucun reglage.')
        input('Appuie sur Entree pour demarrer la surveillance... ')
        diagnostic = Diagnostic(app, known, detail)
        watch(diagnostic, known, log)
        log('Rapport : ' + str(report))
    return 0


if __name__ == '__main__':
    try:
        if len(sys.argv)==5 and sys.argv[1]=='--worker':
            sys.exit(worker(sys.argv[2], sys.argv[3], sys.argv[4]))
        sys.exit(main())
    except KeyboardInterrupt:
        print('\nDiagnostic interrompu.'); sys.exit(130)
    except Exception as exc:
        print('Erreur :', repr(exc), flush=True); sys.exit(1)
