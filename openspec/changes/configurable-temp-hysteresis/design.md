# Design

## Context

Voir `proposal.md` — Why pour la motivation, et
`specs/auto-start-stop-plugin/spec.md` pour le contrat de comportement.

État actuel :

- `should_be_turned_off` compare `projected_temp` à `target_temp ± TEMP_HYSTERESIS`
  dans quatre conditions (arrêt et reprise, chauffage et climatisation).
- Les deux paramètres de détection (`dt_min`, `error_threshold`) sont des
  `RestoreNumber`, reliés au manager par le pont `ControlState` du registre ; le
  niveau est une étiquette dérivée de cette paire.
- CONTRIBUTING §5 déclare `TEMP_HYSTERESIS` normative.

## Decisions

### D1 — Une marge unique, symétrique, par thermostat

Une seule valeur `h` sert aux quatre comparaisons. Séparer marge d'arrêt et
marge de reprise, ou chauffage et climatisation, multiplierait les réglages sans
cas d'usage identifié : les deux besoins exprimés (pièce lente, équipement à
bande morte large) se règlent tous deux en réduisant la même marge.

### D2 — `TEMP_HYSTERESIS` devient la valeur par défaut

La constante reste dans `algorithm.py` et vaut toujours 0,5 °C ; elle est
désormais égale à `DEFAULT_TEMP_HYSTERESIS` (`const.py`), qui sert de semence à
l'entité. Un thermostat qui ne touche pas au réglage garde exactement le
comportement précédent, ce qui respecte le caractère normatif de la constante.

### D3 — Hors du niveau

Les niveaux nommés restent des paires `(dt_min, error_threshold)`.
`derive_level` / `_derive_level` ne reçoivent pas l'hystérésis ; `apply_level`
et `apply_parameters` ne la touchent pas, et `apply_temp_hysteresis` ne touche
pas le niveau. Alternative écartée : l'intégrer aux niveaux (triplets) — tout
réglage de la marge aurait alors fait passer le thermostat en `personnalise`,
alors que la marge dépend de l'équipement et non de la vitesse de détection.

### D4 — Critère de lecture, pas mesure

Comme pour `set_params`, `set_temp_hysteresis` ne réinitialise ni l'erreur
accumulée ni la date du dernier basculement. La nouvelle marge s'applique au
cycle suivant à l'observation déjà accumulée.

### D5 — Même chemin de persistance que les deux paramètres

Troisième `RestoreNumber` (`EntityCategory.CONFIG`, mode `BOX`, unité °C), même
cascade de restauration (extra data → entrée dédiée → dernier état → semence
`initial_control_defaults`). `ControlState` gagne un champ `temp_hysteresis`,
transmis par `async_apply_controls` puis
`restore_entity_state` / `async_initialize_controls` en argument optionnel.

L'hystérésis est appliquée **indépendamment** de la paire : les gardes
`dt_min is not None and error_threshold is not None` ne sont pas étendues, afin
qu'une installation mise à niveau (paire restaurée, hystérésis absente)
s'initialise comme avant. Une valeur absente laisse l'algorithme à sa valeur
courante (0,5 °C au démarrage). `restore_entity_state` ne réécrit le champ du
pont que lorsqu'une valeur est fournie, pour ne pas masquer l'état que l'entité
restaurera ensuite.

### D6 — Bornes et robustesse

L'entité refuse toute écriture hors de 0,0 → 1,0 °C par une
`ServiceValidationError`, comme les deux autres. 0,0 est accepté : arrêt et
reprise se font alors à la consigne projetée, et `dt_min` reste le seul
garde-fou contre les cycles rapprochés. Côté algorithme, une valeur négative ou
non finie retombe sur la valeur par défaut au lieu de casser le cycle.

### D7 — Pas de modification du flux de configuration ni du dashboard

Le flux de configuration ne porte plus de paramètre de détection depuis
`parameters-as-entities` ; l'hystérésis suit la même règle. La carte du
dashboard est laissée telle quelle dans ce change (suivi séparé) ; l'entité
reste pilotable par les moyens standard de Home Assistant.

## Risks / Trade-offs

- Une valeur très faible (0,0–0,1 °C) avec un `dt_min` court peut rapprocher les
  basculements ; `dt_min` reste appliqué entre deux décisions et la valeur par
  défaut est inchangée.
- La section `Purpose` de la spec principale mentionne « cinq contrôles » ; elle
  sera réalignée lors de l'archivage.
