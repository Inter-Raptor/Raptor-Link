"""Offline sanity check for the private Windows runtime. No hardware/network calls."""
from pathlib import Path
import sys


def verify():
    root = Path(__file__).resolve().parent
    lib = root / 'runtime' / 'Lib'
    expected = root / 'runtime' / 'python.exe'
    if Path(sys.executable).resolve() != expected.resolve():
        raise RuntimeError('Le controle doit utiliser le Python prive de Raptor Link.')
    import PySide6
    import shiboken6
    import paho.mqtt.client as mqtt
    import paho.mqtt
    from PySide6.QtCore import QCoreApplication, qVersion
    from PySide6.QtNetwork import QLocalSocket, QLocalServer
    from PySide6.QtRemoteObjects import QRemoteObjectNode
    from advanced import optional_python
    for module in (PySide6, shiboken6, mqtt):
        if not Path(module.__file__).resolve().is_relative_to(lib.resolve()):
            raise RuntimeError('Dependance externe au runtime prive : '+module.__name__)
    if PySide6.__version__ != '6.8.3' or shiboken6.__version__ != '6.8.3' or paho.mqtt.__version__ != '2.1.0':
        raise RuntimeError('Versions de dependances inattendues.')
    app = QCoreApplication.instance() or QCoreApplication([])
    node = QRemoteObjectNode()
    socket = QLocalSocket()
    server = QLocalServer()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if Path(optional_python()).resolve() != expected.resolve():
        raise RuntimeError('Le logiciel ne selectionne pas son runtime prive.')
    print('Runtime prive OK : Qt '+qVersion()+', MQTT '+paho.mqtt.__version__)


if __name__ == '__main__':
    try:
        verify()
    except Exception as exc:
        print('Dependances invalides : '+str(exc), file=sys.stderr)
        sys.exit(1)
