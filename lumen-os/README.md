# Lumen OS

Debian stable minimale (sans interface) + session Wayland `labwc` + **Lumen Shell** :
barre de menus, Dock avec zoom, Centre de contrôle, Lumen Recherche, style liquid glass.
Tout est branché sur de vrais outils, sous des noms Lumen.

## Les noms
| Nom Lumen | Outil réel dessous |
|---|---|
| Lumen Web | Firefox ESR |
| Lumen Fichiers | Thunar |
| Lumen Terminal | foot |
| Lumen Notes | Mousepad |
| Lumen Son | PipeWire / pavucontrol |
| Lumen Réseau / Réglages | NetworkManager |
| Lumen Photos | Ristretto |

## Construire l'ISO
    sudo ./build-iso.sh        # produit lumen-os.iso

## Raccourcis
- Super + Espace : Lumen Recherche
- Super + C : Centre de contrôle
- Super + Entrée : Lumen Terminal, Super + E : Lumen Fichiers
- Alt + Tab : changer de fenêtre, Super + Q : fermer

## Centre de contrôle (réel)
Wi-Fi (nmcli), Bluetooth (rfkill), mode sombre, capture (grim), luminosité (brightnessctl),
volume (wpctl), redémarrer / éteindre (systemctl).

## Limites de cette v0.1
- Le flou du verre est simulé à partir du fond d'écran : il ne floute pas encore les fenêtres derrière.
  Le vrai flou dynamique demandera un compositeur modifié.
- Non testé sur un vrai Wayland : les premiers essais en VM vont servir à régler la session.
- Installateur non inclus (système live uniquement).
