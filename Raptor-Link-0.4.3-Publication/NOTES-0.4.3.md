# Raptor Link 0.4.3 — Release candidate

## Français
- Nouvelle interface simplifiée indépendante ; mode avancé conservé.
- Association des profils iCUE aux presets WLED ou aux sources RGB, détection du profil actif toutes les 2 secondes environ.
- Blanc fixe, extinction générale, retour aux animations iCUE, marche forcée et automatique.
- Luminosité WLED en temps réel ; extinction sur inactivité configurable par éclairage.
- Démarrage Windows et démarrage réduit près de l'horloge, réglables indépendamment.
- MQTT facultatif, découverte Home Assistant, profils suivant/précédent en boucle.
- Installeur Windows x64 prévu avec Python privé, Qt/PySide6 et MQTT embarqués ; sauvegarde et migration des paramètres.

## English
- New simple interface; existing advanced mode retained.
- Associate iCUE profiles with WLED presets or RGB sources; active profile checked approximately every two seconds.
- Fixed white, global off, return to native iCUE animations, forced-on and automatic modes.
- Live WLED brightness; configurable per-light idle shutdown.
- Independent Windows startup and start-minimized settings.
- Optional MQTT, Home Assistant discovery and circular next/previous profile commands.
- Planned self-contained Windows x64 installer with private Python, Qt/PySide6 and MQTT, configuration backup and migration.

## MQTT (default prefix / préfixe par défaut)
| Topic | Payload |
|---|---|
| `raptor-link/action/set` | `next`, `previous`, `white` |
| `raptor-link/power/set` | `ON`, `OFF` |
| `raptor-link/brightness/set` | `0`–`255` |

Send commands without retain / Envoyer sans retain.

## Limitations / Known issues
Native iCUE animation brightness is not controlled; fixed-white brightness is supported. The iCUE profile interface is undocumented and may change with updates. Cooling presets are experimental. MQTT is local without TLS. Full Windows installer, upgrade and MQTT hardware tests still required. Review third-party redistribution terms (including Qt/PySide6 and Corsair SDK) before public distribution; the repository MIT license does not replace third-party licenses.

## Release checklist
- [ ] Windows CI green; installer and SHA256 available.
- [ ] Install on clean Windows x64 without system Python, including offline installation.
- [ ] Upgrade an existing installation, verify settings backup and optional preview migration.
- [ ] Check Windows startup/minimized, iCUE, WLED and real MQTT commands.
- [ ] Check licenses and notices, README and screenshots.
- [ ] Merge reviewed source to main, then create a stable `v0.4.3` release with installer and SHA256. Do not publish a prerelease tag: old clients also detect prereleases.
