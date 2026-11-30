# Tasks

## 1. Constantes et algorithme

- [x] 1.1 `const.py` : ajouter `CONF_TEMP_HYSTERESIS`, `DEFAULT_TEMP_HYSTERESIS`
      (0,5), `TEMP_HYSTERESIS_MIN_VALUE` / `MAX_VALUE` / `STEP` (0,0 / 1,0 / 0,1),
      `ENTITY_TEMP_HYSTERESIS_SUFFIX` et `ATTR_TEMP_HYSTERESIS`.
- [x] 1.2 `algorithm.py` : garder `TEMP_HYSTERESIS` (= défaut), ajouter
      `set_temp_hysteresis` et la propriété `temp_hysteresis`, et les utiliser
      dans les quatre comparaisons de `should_be_turned_off`.
- [x] 1.3 Vérifier que `set_temp_hysteresis` ne touche ni l'erreur accumulée, ni
      la date de basculement, ni le niveau, et qu'une valeur invalide retombe sur
      le défaut.

## 2. Modèle, pont d'état et registre

- [x] 2.1 `models.py` : ajouter la clé à `SEED_KEYS` et `default_config()`, et la
      semer dans `initial_control_defaults()` sans l'inclure dans la dérivation.
- [x] 2.2 `registry.py` : ajouter `temp_hysteresis` à `ControlState`, le
      transmettre dans `async_apply_controls()`, ajouter le sixième contrôle à
      `_PLUGIN_SUFFIXES` et à `ensure_entities()`.

## 3. Manager et entité

- [x] 3.1 `manager.py` : propriété `temp_hysteresis`, `apply_temp_hysteresis()`
      (journal d'événement, publication unique, no-op sans changement) et
      argument optionnel dans `restore_entity_state()` /
      `async_initialize_controls()`, appliqué indépendamment de la paire.
- [x] 3.2 `manager.py` : publier `ATTR_TEMP_HYSTERESIS` dans
      `add_custom_attributes()`.
- [x] 3.3 `number.py` : ajouter `AutoStartStopTempHysteresisNumber` (bornes,
      pas, unité °C, refus hors bornes, écriture via `apply_temp_hysteresis`).
- [x] 3.4 `translations/en.json`, `fr.json` : libellé de l'entité.

## 4. Tests

- [x] 4.1 `test_algorithm.py` : défaut 0,5 inchangé ; avec 0,2 la reprise a lieu
      à `consigne - 0,2` et pas à `consigne - 0,1` ; l'arrêt utilise la même
      marge ; climatisation symétrique ; accumulation préservée ; valeurs
      invalides.
- [x] 4.2 `test_number.py` : bornes, défaut, refus hors bornes, écriture sans
      reclassement du niveau, choix d'un niveau sans effet sur l'hystérésis.
- [x] 4.3 `test_manager.py` : attribut publié, `apply_temp_hysteresis`,
      restauration sans hystérésis (repli 0,5 avec paire appliquée).
- [x] 4.4 `test_models.py` : semence par défaut, indépendance vis-à-vis du
      niveau, valeurs inutilisables.
- [x] 4.5 `test_entity_state.py` : écriture puis redémarrage, et mise à niveau
      sans état sauvegardé pour la nouvelle entité.
- [x] 4.6 Adapter les tests qui dénombrent les contrôles ou les libellés (cinq →
      six) : `test_registry.py`, `test_entity_state.py`, `test_setup.py`,
      `test_vocabulary.py`.
- [x] 4.7 `python -m pytest tests/` passe en entier.

## 5. Documentation et spécification

- [x] 5.1 `README.md` et `README-fr.md` : documenter l'entité (bornes, défaut,
      conditions d'arrêt et de reprise, indépendance du niveau).
- [x] 5.2 Delta `specs/auto-start-stop-plugin/spec.md` ;
      `openspec validate --all --strict` sans échec.
