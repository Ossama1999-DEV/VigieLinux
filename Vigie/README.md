# Vigie Linux · 1.0

Vigie surveille un poste Linux, exécute les tests d’un projet et cherche une correction lorsqu’une règle de recherche est activée. L’agent fonctionne aussi hors ligne. La détection d’anomalies et le réglage de paramètres se font sur le processeur, sans compte, sans clé API et sans téléchargement de modèle. La correction de code par Ollama est une extension facultative.

## Démarrer en une minute

Utilisez un compte Linux ordinaire avec Python 3.10 ou plus récent, la bibliothèque standard complète, dont SQLite et zlib, et un navigateur récent pour la console. L’exemple intégré demande aussi la commande `python3` dans le chemin système. Aucun module pip n’est requis.

Avec l’exécutable autonome, placez-vous dans son dossier.

```bash
python3 Vigie.pyz demo
```

Avec l’archive des sources, placez-vous dans le dossier décompressé `Vigie`.

```bash
python3 -m vigie demo
```

Le raccourci `sh lancer.sh` ouvre aussi la démo. Si le navigateur ne s’ouvre pas, utilisez **le lien complet affiché dans le terminal**. Il contient le jeton privé de cette session. L’adresse écoute seulement sur `127.0.0.1`. Ne partagez pas ce lien. La fermeture de l’onglet laisse l’agent tourner. **Ctrl+C** l’arrête.

### Vérifier le premier correctif

1. Dans **Vue d’ensemble**, observez les mesures réelles de la machine. Seul le logiciel testé est un exemple. Son fichier temporaire disparaît à l’arrêt.
2. Ouvrez **Tests et correctifs**. Le banc simule des rafales reçues par une file qui traite 24 trames par période. Une capacité de 16 entraîne 7 200 pertes sur le scénario.
3. Dépliez un essai pour lire la sortie et le code retour. Parmi les sept capacités étudiées, 40 est la plus petite sans perte. La confirmation repart d’une copie propre.
4. Cliquez sur **Appliquer et retester**, puis confirmez. Attendez la fin du cycle. L’alerte issue du banc disparaît. **Restaurer** remet la version précédente et relance les tests. La réapparition de l’alerte est alors attendue.

Ce résultat concerne les données de l’exemple. Une limite de 40 n’est pas un réglage recommandé pour un autre système.

## Surveiller une machine

Les commandes ci-dessous partent du dossier des sources. Pour utiliser l’exécutable autonome, remplacez `python3 -m vigie` par `python3 Vigie.pyz`.

```bash
python3 -m vigie watch
python3 -m vigie watch -c exemples/systeme.json
```

Chaque commande lance un agent. Utilisez-en une à la fois pour le même profil. Par défaut, le premier mode relève les données système sans lancer de tests. Pour suivre un logiciel, copiez le profil d’exemple et changez les paramètres pertinents.

| Champ | Exemple | Effet |
| --- | --- | --- |
| `sample_s` | `3` | Intervalle de mesure en secondes, de 1 à 120. |
| `disk` | `"/"` | Mesure le système de fichiers qui contient ce chemin. |
| `cpu`, `ram`, `disk_pct` | `90`, `88`, `90` | Seuils en pourcentage. Deux mesures consécutives sont nécessaires. |
| `process` | `"acquisition"` | Nom exact du processus Linux dans `/proc/PID/comm`. Une absence déclenche une alerte immédiate. |
| `rss_mb` | `512` | Seuil de mémoire résidente cumulée en Mio. Zéro désactive ce contrôle. |
| `log_file` | `"/var/log/acquisition.log"` | Fichier texte accessible en lecture. Chaîne vide pour désactiver le suivi. |

Pour déterminer le nom exact, utilisez `cat /proc/1234/comm` avec le PID concerné. Le nom peut être tronqué par Linux. Plusieurs instances du même nom sont additionnées, y compris les pages partagées de leur RSS. Un processus présent mais bloqué peut échapper à ce contrôle. Ajoutez un test fonctionnel de réponse si nécessaire.

Le journal est suivi à partir de sa fin. Vigie compte les nouvelles lignes complètes contenant des termes comme `ERROR`, `FATAL`, `panic` ou `segfault` sans en conserver le texte. Une alerte reste active 30 secondes après le dernier signal. En cas de rotation, la lecture reprend sur le nouveau fichier. Au-delà de 256 Kio reçus entre deux mesures, seule la fin est contrôlée et une alerte signale la limite.

### Interpréter les alertes

- Le processeur est mesuré par différence des compteurs Linux. Le temps inactif et l’attente d’E/S sont retranchés. La mémoire utilisée correspond à `MemTotal − MemAvailable`. Le disque affiche la part occupée. En conteneur, ces données peuvent refléter l’hôte et ne tiennent pas compte des quotas cgroup.
- À la 21e mesure, le modèle k-NN compare le vecteur CPU, mémoire, disque et RSS aux cinq observations les plus proches parmi les 240 précédentes au maximum. L’échelle de chaque mesure est normalisée. L’alerte exige deux distances successives au-dessus d’un seuil calculé avec la médiane et l’écart absolu médian. Une distance n’est pas une probabilité de panne.
- Les projections de mémoire, RSS et disque utilisent au plus 60 observations, avec 12 points minimum, 30 secondes de recul, une hausse minimale et un coefficient de détermination d’au moins 0,85. Seuls les franchissements estimés dans l’heure sont affichés. Un changement de charge peut invalider la projection.
- Les seuils restent utiles pendant l’apprentissage et lorsqu’une surcharge prolongée finit par entrer dans le profil habituel. Le modèle repart à zéro au démarrage ou après une longue interruption.

## Brancher un projet C++, Python ou autre

### Exemple C++ fourni

Depuis les sources, avec GNU Make, g++ et Python 3 disponibles, lancez la version compilée du banc.

```bash
python3 -m vigie watch -c exemples/cpp/profil.json
```

Dans cet exemple, une validation **modifie réellement** `exemples/cpp/acquisition.json`. La compilation et le binaire restent dans des copies temporaires.

### Votre propre projet

Créez un profil sur un projet de confiance disposant déjà de sa commande de test. La première commande écrit `.vigie.json` dans le projet et refuse d’écraser un profil existant.

```bash
python3 -m vigie init ~/mon-projet make test
python3 -m vigie watch -c ~/mon-projet/.vigie.json
```

Pour une suite Python, vous pouvez initialiser avec `python3 -m vigie init ~/mon-projet python3 -m unittest discover -s tests`. Pour CMake, indiquez un script de test de confiance qui configure et construit dans la copie avant d’appeler CTest. Le dossier `build` local n’est pas copié.

Le profil généré lance **uniquement vos tests**. Les chemins relatifs sont résolus depuis le dossier du profil. La commande est un tableau d’arguments sans interprétation implicite par un shell. Le code de sortie zéro signifie un succès. Les paramètres se modifient dans le JSON puis se rechargent au redémarrage.

Par défaut, le premier cycle démarre immédiatement, puis un nouveau cycle commence 300 secondes après la fin du précédent. `test_every_s` accepte de 10 à 86 400 secondes. `timeout_s` fixe la limite pour chaque commande de test, de 1 à 3 600 secondes. Une nouvelle alerte système peut avancer le prochain cycle si le dernier s’est terminé depuis au moins 30 secondes. Une seule suite s’exécute à la fois. Les sondes restent actives pendant les essais, qui peuvent eux-mêmes augmenter la charge.

**Pause** suspend les futurs cycles automatiques. **Interrompre** vise le cycle en cours. Un appel de modèle déjà engagé peut devoir se terminer avant l’annulation. Le bouton **Lancer un cycle** permet une nouvelle recherche manuelle. À version et résultat de référence identiques, les cycles automatiques suivants relancent les tests de référence sans répéter la recherche coûteuse.

### Régler un paramètre automatiquement

Pour autoriser des essais sur une clé numérique d’un fichier JSON, remplacez `"tune": null` dans votre profil par un bloc adapté. Voici un profil complet minimal.

```json
{
  "name": "Acquisition",
  "project": ".",
  "command": ["make", "test"],
  "tune": {
    "file": "acquisition.json",
    "key": "capacite",
    "values": [16, 24, 32, 40, 48, 56, 64],
    "max_trials": 6
  }
}
```

La clé doit être unique, numérique et au premier niveau. L’agent essaie exclusivement les valeurs déclarées, dans la limite de 16 essais par cycle. Un modèle de régression par processus gaussien sélectionne la prochaine valeur en fonction des résultats précédents. La meilleure valeur observée dépend du budget et de la qualité des tests.

Pour optimiser un projet dont les tests passent déjà, faites écrire à la commande une ligne finale de type `VIGIE_SCORE=42.5`. **Une valeur plus petite est meilleure.** Vigie exige une amélioration de plus de 1 % et une seconde validation. Sans score, seule la résolution d’un échec motive une proposition. Utilisez un indicateur stable, par exemple un nombre de pertes plus une pénalité mémoire, et des tests de non-régression indépendants.

### Corriger du code avec Ollama en option

Le profil `exemples/ollama/profil.json` vise un défaut d’arrondi dans `convertir.cpp`. Il nécessite un serveur Ollama local, un modèle déjà téléchargé, GNU Make, g++ et Bubblewrap avec les espaces de noms Linux autorisés. Le modèle n’est pas livré avec Vigie. Le téléchargement initial nécessite du réseau.

```bash
ollama pull qwen2.5-coder:7b
python3 -m vigie watch -c exemples/ollama/profil.json
```

Sur des données internes, vérifiez l’autorisation de votre organisation et le fonctionnement local du serveur. Pour désactiver les fonctions cloud d’Ollama, configurez `OLLAMA_NO_CLOUD=1` dans **l’environnement du serveur Ollama**, redémarrez-le, puis vérifiez sa configuration. Changer la variable seulement dans le terminal de Vigie n’agit pas sur un serveur déjà lancé.

En cas d’échec, Vigie transmet à `127.0.0.1:11434/api/chat` le seul fichier autorisé, un extrait de la sortie d’échec et, le cas échéant, la tentative précédente. Il valide une réponse JSON limitée à un diagnostic et au remplacement d’un extrait unique. `code.file` désigne un fichier source UTF-8 d’au plus 14 000 caractères. Le mode `code` impose `"sandbox": "bubblewrap"` et ne se combine pas avec `tune`. Les essais ont lieu dans une copie avec un espace réseau séparé. Si l’isolation échoue, l’exécution est bloquée. Une réponse de modèle et des tests réussis ne garantissent pas la justesse du code. Relisez le diff et testez sur votre chaîne habituelle avant intégration.

## Sauvegarde, périmètre et confidentialité

- Les essais utilisent un instantané de 128 Mio et 8 000 fichiers au maximum. Les liens symboliques et fichiers spéciaux sont refusés. Les répertoires Git, SVN, build, dist, node_modules, environnements virtuels et plusieurs fichiers sensibles usuels sont exclus. Voir `vigie/config.py` pour le détail. Cette exclusion ne constitue pas un détecteur de secrets.
- Le mode `copy` protège les sources contre les modifications **relatives au dossier de travail**. Il ne confine pas le programme. Une commande de test peut accéder au réseau et aux chemins absolus avec les droits de votre utilisateur. Utilisez uniquement des projets, profils et commandes de confiance. Évitez les comptes privilégiés, le matériel en fonctionnement et les environnements de production. Les limites de temps et de taille ne remplacent pas une machine virtuelle dédiée.
- Les essais sont lancés avec un environnement réduit, un répertoire personnel temporaire et un chemin de recherche limité à `/usr/local/bin:/usr/bin:/bin`. Les programmes doivent pouvoir s’exécuter avec ces contraintes. Une sortie très volumineuse est interrompue ou tronquée. Le dernier extrait enregistré est limité à 2 400 caractères.
- Le projet original ne reçoit une modification proposée qu’après confirmation. Vigie vérifie l’empreinte des fichiers inclus, conserve une sauvegarde et remplace un seul fichier ordinaire appartenant à votre utilisateur. La restauration refuse d’écraser une modification ultérieure. Le remplacement préserve les droits Unix usuels, sans garantie de reprise des ACL et attributs étendus. Évitez les écritures concurrentes et utilisez un dépôt versionné.
- Hors démo, les 1 000 derniers événements et la dernière sauvegarde sont locaux dans `$XDG_STATE_HOME/vigie` ou `~/.local/state/vigie`. La console affiche les 200 derniers événements, 900 mesures et 10 cycles récents au maximum, plus le cycle justifiant la proposition si nécessaire. Mesures, sorties détaillées et propositions non acceptées restent en mémoire. La démo utilise un historique temporaire.
- Les rapports HTML et JSON contiennent des chemins, informations machine, extraits de tests et différences de code. Vérifiez-les avant partage. Le masquage de motifs sensibles est partiel. Le rapport HTML est consultable hors ligne, sans contrôle de l’agent.
- Aucune mise en production, réécriture du noyau, relance de service surveillé ni opération Git n’est réalisée par l’agent. Ce logiciel assiste les essais sur poste de développement. Il ne remplace ni un dispositif de sûreté ni un watchdog matériel.

## Automatisation et intégration continue

```bash
python3 -m vigie watch -c exemples/cpp/profil.json --once --report /tmp/vigie-essai.html
python3 -m vigie watch -c exemples/systeme.json --headless
```

`--once` écrit du JSON sur la sortie standard et refuse de remplacer un rapport existant. Le code de sortie vaut **0** sans alerte, **1** en présence d’une alerte ou d’un échec initial, **2** en cas de problème de configuration ou d’exécution bloquée. La démo intacte renvoie donc **1**, même quand une proposition est prête. Une exécution unique ne suffit pas pour apprendre un profil ou établir une prévision.

`--headless` n’ouvre aucun serveur HTTP. Il écrit un événement JSON par ligne. Aucune proposition n’est appliquée dans ce mode. `--no-browser` conserve la console HTTP sans tenter d’ouvrir un onglet.

### Service systemd utilisateur facultatif

Le service fourni surveille uniquement la machine avec le profil `systeme.json`. Les commandes suivantes l’activent dans la session utilisateur. Vérifiez les chemins et l’absence d’une installation du même nom avant copie.

```bash
python3 construire.py
mkdir -p ~/.local/lib/vigie ~/.config/vigie ~/.config/systemd/user
cp -n Vigie.pyz ~/.local/lib/vigie/
cp -n exemples/systeme.json ~/.config/vigie/
cp -n exemples/vigie.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now vigie.service
journalctl --user -u vigie.service -f
```

Pour le désactiver, utilisez `systemctl --user disable --now vigie.service`. Le service utilisateur dépend du gestionnaire de session local. Pour éviter les doublons, arrêtez-le avant d’ouvrir en parallèle le même profil en mode interactif.

## Validation et construction

```bash
python3 -m unittest discover -s tests -v
node tests/ui.test.cjs
python3 construire.py
```

La commande Node.js 18+ est facultative. Elle exerce les interactions avec un document simulé. Le script de construction refuse d’écraser la destination. L’exécutable contient la console, les modules et le banc Python. Les exemples C++, le service et les tests restent dans les sources.

### Vérifications effectuées sur cette version

La démo et l’exemple C++ ont été exécutés sous Debian 13. Les contrôles incluent le déclenchement d’alertes, la projection d’une tendance sur données synthétiques, les essais de paramètres, les conflits de fichier, le retour arrière, les délais, la session HTTP privée et les exports. La logique des onglets a été vérifiée sur un document simulé. Le rendu visuel n’a pas été contrôlé dans un navigateur. Les échanges Ollama ont été testés contre un serveur simulé. L’environnement d’essai bloquait les espaces de noms nécessaires à Bubblewrap. Le refus d’exécution a été vérifié, la correction par un vrai modèle reste à tester sur une machine compatible.

## Références techniques

- [Compteurs Linux dans procfs](https://docs.kernel.org/filesystems/proc.html)
- [Options d’isolation Bubblewrap](https://manpages.debian.org/trixie/bubblewrap/bwrap.1.en.html)
- [API locale Ollama](https://docs.ollama.com/api/chat), [réponses structurées](https://docs.ollama.com/capabilities/structured-outputs) et [configuration hors cloud](https://docs.ollama.com/faq)
- [Modèle de l’exemple](https://ollama.com/library/qwen2.5-coder:7b)
- [Services systemd](https://manpages.debian.org/trixie/systemd/systemd.service.5.en.html)
