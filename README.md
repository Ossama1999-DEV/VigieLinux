# VigieLinux

Vigie surveille les ressources d’une machine Linux et affiche ses alertes dans une console web locale. Le mode `esp32` ajoute le suivi d’une carte par USB et six scénarios de test reproductibles.

## Essayer sans carte

Sous Linux ou WSL, avec Python 3.10 ou plus récent, lancer ces commandes depuis la racine du dépôt.

```bash
python3 Vigie.pyz esp32 --check
python3 Vigie.pyz esp32 --scenario coupure
```

Ouvrir **le lien privé complet** affiché dans le terminal, y compris le fragment qui commence par `#`. Dans **Journal**, la coupure simulée déclenche une alerte vers 12 s. La première nouvelle trame valide rétablit la liaison vers 18 s. Le cycle se répète toutes les 30 s. Arrêter avec **Ctrl+C**.

Pour exécuter directement les sources, remplacer `python3 Vigie.pyz` par `python3 -B Vigie`.

## Passer au banc

- [Guide Raspberry Pi, BeagleBone Black et ESP32](Vigie/doc/labo-esp32.md) avec le montage, les six scénarios et les critères de réussite.
- [Programme Arduino-ESP32](Vigie/exemples/esp32/VigieESP32/VigieESP32.ino) à charger sur une carte de test.
- [Supervision Linux, tests et correctifs](Vigie/README.md) pour les modes `watch` et `demo`.
