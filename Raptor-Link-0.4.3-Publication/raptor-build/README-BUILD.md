# Raptor Link 0.4.3 — candidat de publication Windows x64

## Compilation (uniquement sur la machine de build)

Installer NSIS et Python 3.13 x64. Depuis la racine du projet, dans PowerShell :

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\raptor-build\Build-Installer.ps1
```

Le script télécharge les wheels Windows PySide6 6.8.3 (Qt, Shiboken) et paho-mqtt 2.1.0 dans une copie temporaire de `RaptorLink/runtime/Lib`. Il ne modifie aucun paquet global. Il vérifie les imports, les versions, le chemin du Python privé et la création des objets Qt et MQTT avant de compiler le fichier `Raptor-Link-Setup-0.4.3-RC.exe`. NSIS refuse de compiler si les dépendances sont absentes. Le paquet final contient le runtime et les bibliothèques : aucune installation Python, aucun pip ni téléchargement de dépendances sur le PC final. Le test d'import est rejoué à l'installation, avant la migration des paramètres.

## Validation avant publication

- Tester sur Windows x64 vierge sans Python installé, hors connexion pour l'installation.
- Tester la mise à niveau depuis la 0.4.2 puis l'import optionnel des paramètres de préversion.
- Vérifier le profil iCUE, le mode blanc, le retour en automatique et le MQTT avec un broker réel.
- Vérifier la notification de mise à jour et les raccourcis.
- Garder le tag GitHub en brouillon jusqu'à validation ; les versions historiques peuvent proposer les préversions.

Configuration : `%LOCALAPPDATA%\AuroraWLED` ; sauvegardes : `%LOCALAPPDATA%\AuroraWLED-backups`.

### Réglages de démarrage et MQTT

Dans le mode simplifié, **Réglages** permet de choisir le démarrage Windows et le lancement près de l'horloge indépendamment. La version portable enregistre les préférences mais ne modifie pas le registre Windows de la version installée.

MQTT : configurer le broker dans le mode avancé. Avec le préfixe par défaut `raptor-link`, publier sans retain : `action/set` = `next` ou `previous` (cycle circulaire), `power/set` = `ON` ou `OFF`, `brightness/set` = entier 0–255. Les LED Corsair sont éteintes si leur contrôle est activé ; la luminosité des animations natives iCUE reste non pilotable. Tester le cycle, les boutons Home Assistant et le lancement Windows avec le véritable installeur.
