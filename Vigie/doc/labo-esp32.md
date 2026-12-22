# Banc de test Vigie et ESP32

L’objectif du premier essai est de voir une carte passer de **En ligne** à **Liaison perdue**, puis de retrouver **En ligne** après réception d’une nouvelle trame valide. Le journal conserve les transitions.

| Matériel | Rôle | À préparer |
| --- | --- | --- |
| PC sous Windows avec WSL ou Linux | Simulation, programmation de la carte, navigateur | Git, Python 3.10+, Arduino IDE avec le support ESP32 et un client SSH |
| Raspberry Pi **ou** BeagleBone Black | Exécution de Vigie sur l’hôte Linux | Python 3.10+ avec SQLite et zlib, port USB hôte, accès SSH si le navigateur est sur le PC |
| Carte de développement ESP32 | Exécution de la boucle surveillée | Carte d’essai, câble USB **de données** et port série relié à `Serial` |

Commencer avec un seul hôte Linux et un seul ESP32. Aucun câblage GPIO, capteur ou serveur MQTT n’est nécessaire. Le modèle k-NN de Vigie analyse les ressources de l’hôte Linux. La carte est surveillée avec des compteurs, un délai de silence et un seuil mémoire. Vigie ne flashe pas la carte et ne la redémarre pas.

## 1. Valider le logiciel sous WSL ou Linux

Depuis la racine d’un clone existant de VigieLinux, récupérer la branche du banc.

```bash
git fetch origin
git switch feat/esp32-watchdog-lab
git pull --ff-only
python3 --version
python3 -B Vigie esp32 --check
python3 -B Vigie esp32 --scenario coupure
```

Si la branche est déjà extraite et à jour, les deux commandes `esp32` suffisent. Le contrôle `--check` utilise une horloge simulée et les seuils par défaut. Il doit afficher six lignes `OK`, puis sortir avec le code 0. La deuxième commande lance le scénario en boucle avec l’horloge de l’hôte.

Copier dans le navigateur **tout le lien privé fourni dans le terminal**, y compris le `#` et ce qui suit. Le jeton disparaît de la barre d’adresse après chargement. En cas de « Session indisponible », reprendre le lien du processus en cours. Ne pas partager le lien. Arrêter avec **Ctrl+C** avant de lancer un autre scénario sur le même port.

## 2. Observer les six scénarios

Remplacer `coupure` dans `--scenario coupure` par le nom souhaité. Un cycle dure 30 s et commence à `t = 0`. Les horaires ci-dessous sont les attentes du simulateur avec le seuil de 32 Kio. Sur une carte, le démarrage du programme et celui du navigateur sont indépendants.

| Nom | Valeur de `VIGIE_SCENARIO` | Comportement | Critère de réussite |
| --- | ---: | --- | --- |
| `normal` | 0 | Une trame par seconde | Le nombre de messages valides progresse sans alerte ESP32 si la mémoire est suffisante. |
| `coupure` | 1 | Silence de 8 s à 18 s | Dernière trame à 7 s, perte à 12 s, reprise à 18 s. |
| `blocage` | 2 | La trame de 7 s est répétée dix fois | Les doublons augmentent. La perte et la reprise suivent les mêmes horaires que pour la coupure. |
| `redemarrage` | 3 | Les compteurs repartent de zéro à 8 s | Un événement « redémarrage possible » apparaît par cycle. |
| `memoire` | 4 | La valeur annoncée tombe à 8 Kio de 8 s à 18 s | Alerte mémoire à 10 s, puis fin de l’alerte à 18 s. La liaison reste active. |
| `invalide` | 5 | Le JSON est tronqué de 8 s à 18 s | Alerte de format à 10 s, perte à 12 s, puis fin des deux alertes à 18 s. |

**Vue d’ensemble** affiche la liaison, l’âge du dernier message, la mémoire libre et le temps de fonctionnement. **Liaison ESP32** détaille les doublons, les trames illisibles et les redémarrages possibles. Pour distinguer les alertes Linux, filtrer le **Journal** avec `ESP32`. **Configuration** présente les seuils actifs.

## 3. Charger le programme de test

1. Sur le PC, ouvrir [VigieESP32.ino](../exemples/esp32/VigieESP32/VigieESP32.ino) dans Arduino IDE. Utiliser une carte réservée aux essais. Le téléversement remplace le programme actuellement installé.
2. Choisir le modèle exact et le port de la carte. Conserver `#define VIGIE_SCENARIO 0` pour les premières mesures. Compiler puis téléverser.
3. Vérifier brièvement dans le moniteur série à 115 200 bauds qu’une ligne `VIGIE1` arrive chaque seconde. Selon le modèle, vérifier le port USB utilisé et le routage de `Serial` vers UART ou USB CDC.
4. Fermer le moniteur série. Débrancher la carte du PC et la connecter au port USB hôte de la machine Linux.

Les valeurs 1 à 5 du tableau servent à rejouer les incidents sur la carte en recompilant le programme. Seules les données émises changent. Le scénario mémoire n’épuise aucune ressource et le scénario redémarrage ne provoque aucun reset physique. Le tableau de bord identifie les scénarios USB de test. Remettre la valeur 0 pour les essais réels.

## 4. Lancer Vigie sur l’hôte Linux

Depuis le répertoire du dépôt sur le PC, remplacer `utilisateur@adresse-du-pi` par le compte et l’adresse du Raspberry Pi ou de la BeagleBone Black. Utiliser un dossier dédié à ce banc. Le fichier autonome suffit sur l’hôte.

```bash
ssh utilisateur@adresse-du-pi 'mkdir -p ~/vigie-labo'
scp Vigie.pyz utilisateur@adresse-du-pi:vigie-labo/
ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 utilisateur@adresse-du-pi
```

Dans la session SSH ainsi ouverte, repérer le port réel de la carte.

```bash
cd ~/vigie-labo
python3 --version
python3 Vigie.pyz esp32 --check
ls -l /dev/serial/by-id/ 2>/dev/null
ls -l /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
```

Remplacer `/dev/ttyUSB0` ci-dessous par le port trouvé. Préférer le lien complet `/dev/serial/by-id/…` quand il est disponible pour retrouver la même carte après reconnexion.

```bash
python3 Vigie.pyz esp32 --usb /dev/ttyUSB0
```

Garder la session SSH ouverte. Depuis le PC, utiliser le lien privé de cette session tel qu’affiché, avec `127.0.0.1` et le port `8765`. Le tunnel SSH relie le navigateur au serveur local de l’hôte. Si le port est occupé, arrêter la simulation ou choisir un autre numéro identique aux deux extrémités du tunnel et dans `--port`.

| Symptôme | Vérification |
| --- | --- |
| Port absent | Vérifier le câble de données, l’énumération USB et le chemin du périphérique. Vigie retente l’ouverture toutes les deux secondes. |
| Accès refusé | Comparer les groupes affichés par `id` au groupe du port affiché par `ls -l`. Utiliser un compte autorisé à lire le port. |
| Port occupé | Fermer le moniteur Arduino et les autres lecteurs série. |
| Port ouvert mais aucun message valide | Vérifier le bon programme, la sortie `Serial`, les 115 200 bauds et le préfixe `VIGIE1 `. |
| Agent actif et liaison perdue | Le navigateur communique avec Linux. Le compteur de la carte a cessé de progresser ou les trames sont absentes ou illisibles. |

## 5. Recette sur matériel

Avec le scénario 0, attendre au moins dix messages valides. Débrancher le câble de la carte pendant 30 s, puis le rebrancher. La perte doit rester signalée pendant toute l’absence, même au-delà de 30 s. La réception du premier nouveau message valide doit rétablir la liaison sans relance de l’agent. Vérifier dans le journal qu’une seule alerte de liaison et un seul retour sont enregistrés pour l’incident.

Le délai est calculé sur l’hôte, à partir de la **dernière trame valide reçue**. Vigie indique la perte à la première mesure atteignant 5 s de silence. L’échantillonnage et l’affichage s’effectuent environ une fois par seconde. La charge de Linux et la connexion au navigateur peuvent décaler l’affichage. La supervision n’offre aucune garantie de temps réel strict.

Pour un essai de redémarrage, attendre que le temps de fonctionnement dépasse quelques secondes, puis utiliser le bouton de réinitialisation de la carte de test. Une durée qui diminue produit l’événement « redémarrage possible ». L’alerte de liaison ne se déclenche que si le délai de silence est atteint.

Utiliser **Exporter les données JSON** ou le rapport HTML pour conserver l’essai. Relever les observations de chaque banc avant de conclure.

| Hôte et carte | Révision Git | Dernière trame | Alerte de perte | Reprise | Résultat |
| --- | --- | --- | --- | --- | --- |
| Raspberry Pi + ESP32 | À noter | À mesurer | À mesurer | À mesurer | À vérifier |
| BeagleBone Black + ESP32 | À noter | À mesurer | À mesurer | À mesurer | À vérifier |

## Intégrer la télémétrie à son application

Appeler `vigieTick()` à la fin du travail utile de la boucle que l’on souhaite surveiller. Une tâche séparée peut continuer à émettre alors que la boucle critique est bloquée. Adapter le délai de surveillance avant d’utiliser ce principe pour une tâche qui se met normalement en veille plus de cinq secondes.

Le format est une ligne ASCII, préfixée par `VIGIE1 `, terminée par un saut de ligne et limitée à 256 octets avant ce saut. Exemple de message du programme fourni en mode normal.

```text
VIGIE1 {"seq":42,"uptime_ms":42100,"heap":198720,"reset":1,"test":0}
```

`seq` est le compteur de trames, `uptime_ms` le temps de fonctionnement en millisecondes, `heap` la mémoire libre du tas en octets et `reset` le code de démarrage ESP-IDF. Le champ facultatif `test` indique le scénario 0 à 5. Les valeurs sont des entiers non négatifs. Les autres sorties de la carte sont ignorées.

Le seuil de mémoire se règle avec `--heap-kib 32`. Trois nouvelles mesures consécutives sous ce seuil déclenchent une alerte. Elle prend fin à partir de 110 % du seuil. La valeur `--heap-kib 0` désactive ce contrôle. Le mode `--headless` écrit les événements en JSON sur la sortie standard sans lancer le serveur web.

## Vérification après modification des sources

Depuis la racine du dépôt, ces commandes contrôlent le simulateur, le port série sur pseudo-terminal Linux, le journal et l’interface. Avec `g++`, les tests compilent aussi les six variantes du programme sur l’hôte avec une horloge et un port série simulés. La compilation Arduino pour la carte choisie reste une étape du banc.

```bash
python3 -B Vigie esp32 --check
(cd Vigie && python3 -B -m unittest discover -s tests -v)
PYTHONDONTWRITEBYTECODE=1 node Vigie/tests/ui.test.cjs
python3 -B Vigie/construire.py /tmp/Vigie-labo.pyz
python3 /tmp/Vigie-labo.pyz esp32 --check
```

Le test d’interface demande Node.js 18 ou plus récent. La construction de l’exécutable demande un chemin de destination encore libre.

Références techniques — [Port série Arduino-ESP32](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/serial.html), [mémoire et cause du redémarrage](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/misc_system_api.html), [horloge ESP Timer](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/esp_timer.html) et [redirection de ports SSH](https://man.openbsd.org/ssh.1#L).
