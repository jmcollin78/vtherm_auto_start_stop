# Proposal

## Why

La détection compare la température projetée à la consigne avec une marge fixe,
`TEMP_HYSTERESIS = 0.5` °C, codée en dur dans `algorithm.py` : en chauffage,
l'arrêt exige `projetée >= consigne + 0.5` et le redémarrage
`projetée <= consigne - 0.5` (symétrique en climatisation).

Cette marge unique ne convient pas à toutes les pièces ni à tous les
équipements :

- **Pièce qui refroidit lentement.** Avec une pente de l'ordre de
  -0,07 °C/h, la projection sur `dt_min` vaut pratiquement la température
  courante. Un thermostat arrêté automatiquement reste alors jusqu'à 0,5 °C sous
  la consigne pendant des heures avant de redémarrer.
- **Équipement avec sa propre bande morte.** Une climatisation qui applique déjà
  une hystérésis interne large (par ex. ±1 °C) n'a pas besoin d'une seconde
  marge de 0,5 °C côté plugin ; 0,1 à 0,2 °C suffisent.

Rendre la marge réglable par thermostat corrige les deux cas, sans changer le
comportement de ceux qui conservent la valeur par défaut.

## What Changes

- Une nouvelle entité `number` par thermostat couvert, **auto-start/stop
  hystérésis de température** (0,0 → 1,0 °C, pas de 0,1, défaut 0,5 °C),
  `RestoreNumber` comme les deux paramètres existants.
- L'algorithme lit l'hystérésis du thermostat au lieu de la constante, pour
  l'arrêt **et** le redémarrage, en chauffage **et** en climatisation.
  `TEMP_HYSTERESIS` reste la valeur par défaut normative (0,5 °C).
- L'hystérésis est **indépendante du niveau** : elle ne fait partie d'aucune
  paire nommée, la dérivation du niveau ne la lit pas, choisir un niveau ne la
  modifie pas et la modifier ne fait jamais passer le niveau en `personnalise`.
- Changer l'hystérésis ne réinitialise pas l'erreur accumulée (même principe que
  pour `dt_min` et le seuil).
- L'attribut `auto_start_stop_temp_hysteresis` est publié dans la section
  `auto_start_stop_manager`, à côté de `auto_start_stop_dtmin`.
- Mise à niveau : une installation existante, sans état sauvegardé pour la
  nouvelle entité, démarre à 0,5 °C ; ses autres contrôles restaurent leurs
  valeurs comme avant.

Hors périmètre :

- la carte de configuration du dashboard (`ui/src`, bundle `www/`) n'affiche pas
  encore la nouvelle entité ; elle reste pilotable depuis les cartes d'entité,
  les services et les automatisations. Suivi dans un change séparé.
- le flux de configuration : il ne porte plus aucun paramètre de détection, il
  n'est donc pas modifié.

## Capabilities

### New Capabilities

Aucune.

### Modified Capabilities

- `auto-start-stop-plugin` : ajout de l'hystérésis de température configurable
  (sémantique de détection, entité, bornes, indépendance vis-à-vis du niveau,
  repli par défaut à la mise à niveau) ; la liste des entités publiées, la
  semence initiale, la dérivation du niveau et la section d'attributs sont
  réécrites pour inclure la sixième entité.

## Impact

**Code** — `custom_components/vtherm_auto_start_stop/` :

| Fichier                   | Nature                                                                       |
| ------------------------- | ---------------------------------------------------------------------------- |
| `const.py`                | clé, défaut, bornes, suffixe d'entité et attribut de l'hystérésis            |
| `algorithm.py`            | `set_temp_hysteresis` / `temp_hysteresis`, utilisés par l'arrêt et la reprise |
| `models.py`               | semence de l'hystérésis, hors dérivation du niveau                           |
| `registry.py`             | champ du pont `ControlState`, sixième contrôle créé et supprimé avec les autres |
| `manager.py`              | `apply_temp_hysteresis`, restauration optionnelle, attribut publié           |
| `number.py`               | nouvelle entité `AutoStartStopTempHysteresisNumber`                          |
| `translations/{en,fr}.json` | libellé de l'entité                                                        |

**Tests** — `test_algorithm.py`, `test_number.py`, `test_manager.py`,
`test_models.py`, `test_entity_state.py` étendus ; les tests qui dénombrent les
contrôles (cinq → six) sont adaptés.

**Documentation** — `README.md` et `README-fr.md`.

**Dépendances** — aucune. `vtherm_api >= 0.13.1` inchangé ; aucun changement du
core ni de l'API de délégation.

**Migration** — aucune donnée à migrer : l'absence d'état restauré donne la
valeur par défaut, identique au comportement actuel.
