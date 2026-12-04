# README - Intégration Fil Pilote pour Home Assistant

[![en](https://img.shields.io/badge/lang-en-red.svg)](https://github.com/faizpuru/ha-pilot-wire-climate/blob/master/README.md)
[![fr](https://img.shields.io/badge/lang-fr-blue.svg)](https://github.com/faizpuru/ha-pilot-wire-climate/blob/master/README-fr.md)

## Vue d'ensemble
Cette intégration pour Home Assistant simplifie l'installation de modules fil pilote pour les systèmes de chauffage, en convertissant automatiquement plusieurs entités (`select` et `power`) en une seule entité `climate`. Une entité `sensor` de température peut également être ajoutée en option. Cette intégration est idéale pour contrôler et surveiller les modules fil pilote de chauffage.

### Caractéristiques principales
- Convertit les entités `select` et `power` en une seule entité `climate`.
- Utilise une entité `select` ou `input_select` pour ajuster les modes prédéfinis du fil pilote.
- Utilise l'entité `power` pour détecter si le chauffage est actif.
- Mode par défaut à l'allumage configurable, ou rallumage sur le dernier mode utilisé.
- Seuil de puissance configurable pour déterminer l'état de chauffe.
- Prise en charge optionnelle pour des entité `sensor` de température et d'humidité.

### Compatibilité
L'intégration est compatible avec les appareils suivants ou tout radiateur contrôlé par une entité `select` ou `input_select` :
- **Equation** : SIN-4-FP-21_EQU
- **Legrand** : 064882
- **NodOn** : SIN-4-FP-20, SIN-4-FP-21

## Installation

> [!IMPORTANT]
> Nécessite Home Assistant 2026.8.0 ou plus récent.

### Option 1 : Utilisation de HACS (Home Assistant Community Store)
[![Ouvre Home Assistant et charge le repository dans HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=faizpuru&repository=ha-pilot-wire-climate&category=integration)

1. Utilisez le bouton au dessus ou bien cherchez "Pilot Wire Climate" dans HACS
2. Installez l'intégration, puis redémarrez Home Assistant.

### Option 2 : Installation manuelle
1. Copiez les fichiers de l'intégration dans le répertoire des composants personnalisés de Home Assistant.
2. Redémarrez Home Assistant.
3. Ajoutez l'intégration via l'interface utilisateur de Home Assistant ou en modifiant le fichier `configuration.yaml`.

## Configuration
Pour configurer cette intégration, vous pouvez l'ajouter via l'interface utilisateur de Home Assistant ou configurer manuellement via YAML.

> [!IMPORTANT]  
> Cette intégration est implémentée comme un **Helper** dans Home Assistant et non comme une intégration personnalisée classique.
> 
> Pour initialiser ce helper, suivez ce chemin dans votre interface Home Assistant :
> 1. Paramètres
> 2. Appareils et Services
> 3. Entrées
> 4. Créer une entrée
> 5. Thermostat Fil Pilote
>
> Une fois configuré, l'entité climate apparaîtra dans l'onglet Entrées. Elle sera également automatiquement liée à l'appareil de l'entité select choisie lors de la configuration.

## Configuration YAML

Bien que vous puissiez utiliser `yaml`, il est recommandé d'utiliser l'interface utilisateur, car de plus en plus d'intégrations sont adaptées à cette méthode. Toutes les options sont disponibles dans l'interface utilisateur.

| Clé                | Type    | Requis   | Description                                                                                                                     |
| :----------------- | :------ | :------- | :------------------------------------------------------------------------------------------------------------------------------ |
| `platform`         | string  | oui      | `pilot_wire_climate`                                                                                                            |
| `presets`          | string  | oui      | ID de l'entité `select` ou `input_select` pour ajuster les modes prédéfinis du fil pilote                                       |
| `power`            | string  | non      | ID de l'entité pour détecter si le chauffage est actif ou non                                                                   |
| `temperature`      | string  | non      | ID du capteur de température (pour l'affichage)                                                                                 |
| `humidity`         | string  | non      | ID du capteur d'humidité (pour l'affichage)                                                                                     |
| `additional_modes` | boolean | non      | Prise en charge des 6 ordres (ajoute les modes Confort -1 et Confort -2)                                                        |
| `power_threshold`  | number  | non      | Seuil de puissance (en watts, quelle que soit l'unité du capteur) à partir duquel le radiateur est considéré en chauffe        |
| `default_preset`   | string  | non      | Mode par défaut à l'allumage : `frost_protection`, `eco`, `comfort-2`, `comfort-1` ou `comfort` (par défaut)                   |
| `restore_last_preset` | boolean | non   | Rallume sur le mode utilisé avant l'arrêt, plutôt que sur `default_preset` (par défaut : `false`). Conservé après un redémarrage |
| `setpoints`        | map     | non      | Température (°C) réglée sur le radiateur pour chaque mode : `comfort`, `comfort_1`, `comfort_2`, `eco`, `frost_protection`. Voir [Consignes du radiateur](#consignes-du-radiateur) |
| `name`             | string  | non      | Nom à afficher dans l'interface utilisateur.                                                                                    |
| `unique_id`        | string  | non      | Un identifiant unique pour ce climat. Si deux climats ont le même identifiant unique, Home Assistant renverra une erreur.       |

L’identifiant unique est recommandé pour permettre des modifications de l'icône, de l'ID d'entité ou du nom via l'interface utilisateur.

```yaml
climate:
  - platform: pilot_wire_climate
    name: Radiateur Salon
    unique_id: radiateur_salon_climate
    presets: select.radiateur_mode
    power: sensor.radiateur_puissance
    power_threshold: 10
    temperature: sensor.salon_temperature
    humidity: sensor.salon_humidite
    default_preset: eco
    additional_modes: true
    setpoints:
      comfort: 20
      eco: 17
      frost_protection: 7.5
  ```

## Consignes du radiateur

Le fil pilote n'envoie qu'un ordre (Confort, Éco, Hors-gel…) : le radiateur régule sur les températures réglées sur le radiateur lui-même, que cette intégration ne peut pas lire. Pour les afficher quand même, renseignez la section facultative **Consignes du radiateur** (repliée par défaut) avec la température de chaque mode.

Dès qu'au moins une consigne est renseignée :
- le thermostat affiche la consigne du mode actif comme température cible (aucune quand il est éteint, ou si le mode actif n'a pas de consigne) ;
- régler une température bascule sur le mode disponible dont la consigne est la plus proche (le plus chaud en cas d'égalité). Les modes sans consigne ne sont jamais choisis.

Les consignes sont informatives : elles doivent correspondre à ce qui est réglé sur le radiateur, et les modifier ici ne change pas le radiateur.

## 🤝 Contributions
Les contributions sont les bienvenues ! N'hésitez pas à :

- 🐛 Signaler des bugs
- 💡 Suggérer des améliorations
- 🔀 Soumettre des pull requests

## 📄 Licence
Ce projet est sous licence MIT. Consultez le fichier LICENSE pour plus de détails.

---
Si vous trouvez cette intégration utile, pensez à lui donner une ⭐️ sur GitHub !
