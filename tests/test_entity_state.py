"""Global control coverage and persistent entity-owned operational states."""

from unittest.mock import AsyncMock

import pytest
from homeassistant.core import State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er, restore_state as rs
from homeassistant.helpers.dispatcher import async_dispatcher_send

from custom_components.vtherm_auto_start_stop.algorithm import DT_MIN, ERROR_THRESHOLD
from custom_components.vtherm_auto_start_stop.const import (
    CONF_ENABLED,
    CONF_ENTITY_IDS_ADOPTED,
    CONF_LEVEL,
    CONF_STOP_MODE,
    CONF_VTHERM_UNIQUE_ID,
    DATA_ENTRIES,
    DOMAIN,
    ENTITY_DT_MIN_SUFFIX,
    ENTITY_ENABLE_SUFFIX,
    ENTITY_ERROR_THRESHOLD_SUFFIX,
    ENTITY_LEVEL_SUFFIX,
    ENTITY_STOP_MODE_SUFFIX,
    LEVEL_FAST,
    LEVEL_SLOW,
    MANAGER_NAME,
    VT_DOMAIN,
    CONF_DT_MIN,
    CONF_ERROR_THRESHOLD,
    LEVEL_PERSONNALISE,
)
from custom_components.vtherm_auto_start_stop.registry import (
    ensure_entities,
    get_manager,
)
from tests.test_setup import (
    custom_integrations,
    fake_api,
    mock_versatile_thermostat,
    register_core_entry,
    runtime_for,
)
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
    mock_restore_cache_with_extra_data,
)

#: The five controls of a thermostat, keyed by a stable short name.
CONTROL_SUFFIXES = {
    "switch": ENTITY_ENABLE_SUFFIX,
    "stop_mode": ENTITY_STOP_MODE_SUFFIX,
    "level": ENTITY_LEVEL_SUFFIX,
    "dt_min": ENTITY_DT_MIN_SUFFIX,
    "error_threshold": ENTITY_ERROR_THRESHOLD_SUFFIX,
}

#: The platform of each control, in the same order.
CONTROL_PLATFORMS = {
    "switch": "switch",
    "stop_mode": "select",
    "level": "select",
    "dt_min": "number",
    "error_threshold": "number",
}


def control_ids(hass, unique_id: str) -> dict[str, str | None]:
    """Return the entity id of each control of a thermostat.

    ``select`` is an alias of ``stop_mode`` so the many assertions written
    against the two-control model keep addressing the stop-mode select.
    """
    registry = er.async_get(hass)
    ids = {
        name: registry.async_get_entity_id(
            CONTROL_PLATFORMS[name], DOMAIN, f"{unique_id}_{suffix}"
        )
        for name, suffix in CONTROL_SUFFIXES.items()
    }
    ids["select"] = ids["stop_mode"]
    return ids


@pytest.fixture(autouse=True)
def runtime_dispatcher(monkeypatch):
    monkeypatch.setattr(
        "custom_components.vtherm_auto_start_stop.manager.async_dispatcher_send",
        async_dispatcher_send,
    )
    monkeypatch.setattr(
        "custom_components.vtherm_auto_start_stop.manager.ensure_entities",
        ensure_entities,
    )


def attach_managers(hass, fake_api, cores):
    managers = []
    for core in cores:
        runtime = runtime_for(hass, core)
        manager = fake_api.managers[MANAGER_NAME].create(runtime)
        manager.post_init(runtime.entry_infos)
        managers.append(manager)
    return managers


async def test_global_only_entities_do_not_create_or_modify_configurations(
    hass, fake_api, monkeypatch
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    cores = [register_core_entry(hass, name) for name in ("chambre", "salon")]
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_LEVEL: LEVEL_FAST, CONF_ENABLED: False, CONF_STOP_MODE: "off"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    managers = attach_managers(hass, fake_api, cores)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    switches, selects = [], []
    for core in cores:
        switches.append(
            registry.async_get_entity_id(
                "switch", DOMAIN, f"{core.unique_id}_{ENTITY_ENABLE_SUFFIX}"
            )
        )
        selects.append(
            registry.async_get_entity_id(
                "select", DOMAIN, f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
            )
        )
    assert all(switches) and all(selects)
    # One switch, one stop-mode select, one level select and two numbers per
    # thermostat: five controls each, counted on the global entry.
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 10
    before_data, before_options = dict(entry.data), dict(entry.options)
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": selects[0], "option": "dry"},
        blocking=True,
    )
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": switches[0]},
        blocking=True,
    )
    assert managers[0].enabled is True and managers[0].stop_mode == "dry"
    assert managers[1].enabled is False and managers[1].stop_mode == "off"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert entry.data == before_data and entry.options == before_options
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    managers = attach_managers(hass, fake_api, cores)
    await hass.async_block_till_done()
    assert hass.states.get(switches[0]).state == "on"
    assert hass.states.get(selects[0]).state == "dry"
    assert hass.states.get(switches[1]).state == "off"


@pytest.fixture
async def global_controls(hass, fake_api, monkeypatch):
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    cores = [register_core_entry(hass, name) for name in ("chambre", "salon")]
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_LEVEL: LEVEL_FAST, CONF_ENABLED: False, CONF_STOP_MODE: "off"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    managers = attach_managers(hass, fake_api, cores)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    ids = [control_ids(hass, core.unique_id) for core in cores]
    return entry, cores, managers, ids, reload


async def test_default_edits_initialize_only_new_entities(
    hass, fake_api, global_controls
):
    entry, cores, managers, ids, reload = global_controls
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids[0]["select"], "option": "dry"},
        blocking=True,
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": ids[0]["switch"]}, blocking=True
    )
    reload.reset_mock()
    hass.config_entries.async_update_entry(
        entry, options={CONF_ENABLED: True, CONF_STOP_MODE: "fan_only"}
    )
    await hass.async_block_till_done()
    reload.assert_not_awaited()
    assert [(manager.enabled, manager.stop_mode) for manager in managers] == [
        (True, "dry"),
        (False, "off"),
    ]
    replacements = attach_managers(hass, fake_api, cores)
    assert [(manager.enabled, manager.stop_mode) for manager in replacements] == [
        (True, "dry"),
        (False, "off"),
    ]
    core = register_core_entry(hass, "new")
    new = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert new.enabled is True and new.stop_mode == "fan_only"
    registry = er.async_get(hass)
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 15
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    restored = attach_managers(hass, fake_api, [*cores, core])
    await hass.async_block_till_done()
    assert [(manager.enabled, manager.stop_mode) for manager in restored] == [
        (True, "dry"),
        (False, "off"),
        (True, "fan_only"),
    ]
    reload.reset_mock()
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_LEVEL: LEVEL_SLOW}
    )
    await hass.async_block_till_done()
    # A seed change never reloads a thermostat: the live controls keep their
    # value and only uncovered thermostats would pick up a new seed.
    reload.assert_not_awaited()
    for manager in restored:
        manager.post_init({})
        # The live level is not reset by a seed: it keeps the value the
        # controls were initialised with.
        assert manager._algorithm.level == LEVEL_FAST
    assert [(manager.enabled, manager.stop_mode) for manager in restored] == [
        (True, "dry"),
        (False, "off"),
        (True, "fan_only"),
    ]


async def test_failed_platform_unload_preserves_controls(
    hass, global_controls, monkeypatch
):
    entry, _, managers, ids, _ = global_controls
    monkeypatch.setattr(
        hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)
    )
    assert not await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert all(manager.is_configured for manager in managers)
    assert all(hass.states.get(pair["switch"]).state == "off" for pair in ids)


async def test_ownership_handover_and_coverage_removal(hass, fake_api, global_controls):
    global_entry, cores, managers, ids, _ = global_controls
    registry = er.async_get(hass)
    original_rows = {
        entity_id: registry.async_get(entity_id).id
        for pair in ids
        for entity_id in pair.values()
    }
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids[0]["select"], "option": "dry"},
        blocking=True,
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": ids[0]["switch"]}, blocking=True
    )
    local = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: cores[0].unique_id, CONF_LEVEL: LEVEL_SLOW},
    )
    local.add_to_hass(hass)
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert er.async_entries_for_config_entry(registry, local.entry_id) == []
    assert await hass.config_entries.async_unload(local.entry_id)
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert {
        entity_id: registry.async_get(entity_id).id
        for pair in ids
        for entity_id in pair.values()
    } == original_rows
    assert await hass.config_entries.async_remove(global_entry.entry_id)
    await hass.async_block_till_done()
    assert {
        row.entity_id
        for row in er.async_entries_for_config_entry(registry, local.entry_id)
    } == set(ids[0].values())
    assert all(registry.async_get(entity_id) is None for entity_id in ids[1].values())
    assert all(hass.states.get(entity_id) is None for entity_id in ids[1].values())
    assert managers[1].is_configured is False
    assert get_manager(hass, cores[1].unique_id) is None
    replacement = attach_managers(hass, fake_api, [cores[0]])[0]
    await hass.async_block_till_done()
    assert replacement.enabled is True and replacement.stop_mode == "dry"
    # The dedicated entry no longer overrides the parameters: the restored
    # entity values win, so the level stays the one the global seed produced.
    assert replacement._algorithm.level == LEVEL_FAST
    assert all(
        registry.async_get(entity_id).id == original_rows[entity_id]
        for entity_id in ids[0].values()
    )
    assert await hass.config_entries.async_remove(local.entry_id)
    await hass.async_block_till_done()
    assert all(registry.async_get(entity_id) is None for entity_id in ids[0].values())
    assert all(hass.states.get(entity_id) is None for entity_id in ids[0].values())


async def test_global_addition_preserves_dedicated_entity_states(
    hass, fake_api, monkeypatch
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "local")
    local = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: core.unique_id, CONF_LEVEL: LEVEL_SLOW},
    )
    local.add_to_hass(hass)
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    rows = er.async_entries_for_config_entry(registry, local.entry_id)
    ids = {
        name: registry.async_get_entity_id(
            CONTROL_PLATFORMS[name], DOMAIN, f"{core.unique_id}_{suffix}"
        )
        for name, suffix in CONTROL_SUFFIXES.items()
    }
    ids["select"] = ids["stop_mode"]
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids["select"], "option": "dry"},
        blocking=True,
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": ids["switch"]}, blocking=True
    )
    global_entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_ENABLED: False, CONF_STOP_MODE: "off"}
    )
    global_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(global_entry.entry_id)
    await hass.async_block_till_done()
    assert {
        row.id
        for row in er.async_entries_for_config_entry(registry, global_entry.entry_id)
    } == {row.id for row in rows}
    assert manager.enabled is True and manager.stop_mode == "dry"
    assert hass.states.get(ids["switch"]).state == "on"
    assert hass.states.get(ids["stop_mode"]).state == "dry"
    assert await hass.config_entries.async_remove(local.entry_id)
    await hass.async_block_till_done()
    manager.post_init({})
    assert manager.enabled is True and manager.stop_mode == "dry"


@pytest.mark.parametrize("versioned", [False, True])
@pytest.mark.parametrize("saved", ["switch", "select", "both"])
async def test_native_restoration_and_one_time_legacy_migration(
    hass, fake_api, monkeypatch, versioned, saved
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "chambre")
    ids = {"switch": "switch.historical_enable", "select": "select.historical_mode"}
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": ids}
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: core.unique_id,
            CONF_ENABLED: False,
            CONF_STOP_MODE: "dry",
        },
    )
    entry.add_to_hass(hass)
    states = [
        State(ids[domain], "on" if domain == "switch" else "fan_only")
        for domain in ids
        if saved in (domain, "both")
    ]
    if versioned:
        mock_restore_cache_with_extra_data(
            hass,
            [
                (
                    state,
                    {
                        f"{DOMAIN}_state_version": 1,
                        "value": (
                            state.state == "on"
                            if state.domain == "switch"
                            else state.state
                        ),
                    },
                )
                for state in states
            ],
        )
    else:
        mock_restore_cache(hass, states)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert manager.enabled is (versioned and saved in ("switch", "both"))
    assert manager.stop_mode == (
        "fan_only" if versioned and saved in ("select", "both") else "dry"
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": ids["switch"]}, blocking=True
    )
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids["select"], "option": "off"},
        blocking=True,
    )
    assert entry.options == {}
    assert entry.data[CONF_ENABLED] is False and entry.data[CONF_STOP_MODE] == "dry"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert DOMAIN not in hass.data
    stored = rs.async_get(hass).last_states
    serialized = [
        (stored[entity_id].state, stored[entity_id].extra_data.as_dict())
        for entity_id in set(ids.values())
    ]
    mock_restore_cache_with_extra_data(hass, serialized)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert manager.enabled is True and manager.stop_mode == "off"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


@pytest.mark.parametrize("mode", ["heat", "dry"])
async def test_invalid_restored_mode_is_reported_without_enabling(
    hass, fake_api, monkeypatch, caplog, mode
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "local")
    ids = {"switch": "switch.historical_enable", "select": "select.historical_mode"}
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": ids}
    )
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(ids["switch"], "off"),
                {f"{DOMAIN}_state_version": 1, "value": False},
            ),
            (State(ids["select"], mode), {f"{DOMAIN}_state_version": 1, "value": mode}),
        ],
    )
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_ENABLED: True, CONF_STOP_MODE: "fan_only"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = runtime_for(hass, core)
    runtime.vtherm_hvac_modes = ["off", "heat"]
    manager = fake_api.managers[MANAGER_NAME].create(runtime)
    manager.post_init(runtime.entry_infos)
    await hass.async_block_till_done()
    assert manager.enabled is False and manager.stop_mode == "off"
    assert hass.states.get(ids["select"]).state == "off"
    assert hass.states.get(ids["select"]).attributes["options"] == ["off"]
    assert "unsupported" in caplog.text or "invalid saved control" in caplog.text
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": ids["select"], "option": "dry"},
            blocking=True,
        )
    assert entry.options == {}
    assert manager.enabled is False and manager.stop_mode == "off"


@pytest.mark.parametrize("saved", ["switch", "select", "both"])
async def test_global_controls_retain_partial_historical_core_states(
    hass, fake_api, monkeypatch, saved
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "chambre")
    ids = {
        "switch": "switch.thermostat_chambre_enable_auto_start_stop",
        "select": "select.chambre_thermostat_chambre_auto_start_stop_stop_mode",
    }
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": ids}
    )
    mock_restore_cache(
        hass,
        [
            State(ids[domain], "on" if domain == "switch" else "dry")
            for domain in ids
            if saved in (domain, "both")
        ],
    )
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_ENABLED: False, CONF_STOP_MODE: "off"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert manager.enabled is (saved in ("switch", "both"))
    assert manager.stop_mode == ("dry" if saved in ("select", "both") else "off")
    registry = er.async_get(hass)
    owned = {
        row.entity_id
        for row in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert set(ids.values()) <= owned
    assert len(owned) == 5
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_adoption_is_per_entity_including_later_thermostats(
    hass, fake_api, global_controls
):
    entry, _, _, _, _ = global_controls
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_ENTITY_IDS_ADOPTED: True}
    )
    await hass.async_block_till_done()
    core = register_core_entry(hass, "new")
    ids = {
        "switch": "switch.new_historical_enable",
        "select": "select.new_historical_mode",
    }
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": ids}
    )
    registry = er.async_get(hass)
    previous = registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}",
        config_entry=entry,
        suggested_object_id="obsolete_plugin_name",
    )
    attach_managers(hass, fake_api, [core])
    await hass.async_block_till_done()
    assert registry.async_get(ids["select"]).id == previous.id
    for domain, entity_id in ids.items():
        assert (
            registry.async_get(entity_id).options[DOMAIN][CONF_ENTITY_IDS_ADOPTED]
            is True
        )
        renamed = f"{domain}.user_renamed_new_{domain}"
        registry.async_update_entity(entity_id, new_entity_id=renamed)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for domain in ids:
        assert registry.async_get(f"{domain}.user_renamed_new_{domain}") is not None
        assert registry.async_get(ids[domain]) is None


async def test_old_dedicated_adoption_flag_preserves_existing_renames(
    hass, fake_api, monkeypatch
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "local")
    ids = {"switch": "switch.original_activation", "select": "select.original_mode"}
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": ids}
    )
    local = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: core.unique_id,
            CONF_ENTITY_IDS_ADOPTED: True,
        },
    )
    local.add_to_hass(hass)
    registry = er.async_get(hass)
    existing = registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}",
        config_entry=local,
        suggested_object_id="already_renamed_mode",
    )
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(existing.entity_id).id == existing.id
    assert (
        registry.async_get(existing.entity_id).options[DOMAIN][CONF_ENTITY_IDS_ADOPTED]
        is True
    )
    assert registry.async_get(ids["switch"]) is not None
    assert registry.async_get(ids["select"]) is None
    global_entry = MockConfigEntry(domain=DOMAIN, data={CONF_ENABLED: False})
    global_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(global_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(existing.entity_id).id == existing.id
    assert (
        registry.async_get(existing.entity_id).config_entry_id == global_entry.entry_id
    )
    assert registry.async_get(ids["select"]) is None


async def test_global_discovery_excludes_initially_ineligible_thermostats(
    hass, fake_api, monkeypatch
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    eligible = register_core_entry(hass, "eligible")
    valve = register_core_entry(hass, "valve")
    other_type = register_core_entry(hass, "switch")
    hass.config_entries.async_update_entry(
        valve, data={**valve.data, "auto_regulation_mode": "auto_regulation_valve"}
    )
    hass.config_entries.async_update_entry(
        other_type, data={"thermostat_type": "thermostat_over_switch"}
    )
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_ENABLED: False})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rows = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(rows) == 5
    assert all(row.unique_id.startswith(f"{eligible.unique_id}_") for row in rows)


@pytest.mark.parametrize("kind", ["valve", "switch"])
async def test_eligibility_changes_remove_controls_and_managers(
    hass, fake_api, global_controls, kind
):
    entry, cores, managers, ids, _ = global_controls
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids[0]["select"], "option": "dry"},
        blocking=True,
    )
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": ids[0]["switch"]},
        blocking=True,
    )
    runtime = runtime_for(hass, cores[0])
    if kind == "valve":
        runtime.has_valve_regulation = True
    else:
        runtime.entry_infos["thermostat_type"] = "thermostat_over_switch"
    factory = fake_api.managers[MANAGER_NAME]
    assert factory.supports(runtime) is False
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert all(registry.async_get(entity_id) is None for entity_id in ids[0].values())
    assert all(hass.states.get(entity_id) is None for entity_id in ids[0].values())
    assert get_manager(hass, cores[0].unique_id) is None
    assert managers[0].is_configured is False
    # Two thermostats, one of them no longer covered: five controls remain.
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 5
    runtime.has_valve_regulation = False
    runtime.entry_infos = dict(cores[0].data)
    assert factory.supports(runtime) is True
    manager = factory.create(runtime)
    manager.post_init(runtime.entry_infos)
    await hass.async_block_till_done()
    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == 10
    assert manager.enabled is True and manager.stop_mode == "dry"


async def test_end_to_end_seed_write_level_and_restart(hass, fake_api, monkeypatch):
    """Task 7.1: seed, entity write, level selection and a restart."""
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    core = register_core_entry(hass, "chambre")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_LEVEL: LEVEL_FAST, CONF_ENABLED: True, CONF_STOP_MODE: "off"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    ids = control_ids(hass, core.unique_id)

    # 1. The entry seeds the two numbers from the Fast pair on first coverage.
    assert manager.dt_min == DT_MIN[LEVEL_FAST]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_FAST]
    assert manager.level == LEVEL_FAST
    assert float(hass.states.get(ids["dt_min"]).state) == DT_MIN[LEVEL_FAST]
    assert (
        float(hass.states.get(ids["error_threshold"]).state)
        == ERROR_THRESHOLD[LEVEL_FAST]
    )

    # 2. Writing one number reclassifies the level and drives the manager.
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": ids["dt_min"], "value": 45},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.dt_min == 45
    assert manager.level == LEVEL_PERSONNALISE
    assert hass.states.get(ids["level"]).state == LEVEL_PERSONNALISE

    # 3. Selecting a named level writes both numbers at once.
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids["level"], "option": LEVEL_SLOW},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.dt_min == DT_MIN[LEVEL_SLOW]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_SLOW]
    assert hass.states.get(ids["level"]).state == LEVEL_SLOW
    assert float(hass.states.get(ids["dt_min"]).state) == DT_MIN[LEVEL_SLOW]
    assert (
        float(hass.states.get(ids["error_threshold"]).state)
        == ERROR_THRESHOLD[LEVEL_SLOW]
    )
    # No configuration entry was written and no thermostat reloaded.
    assert entry.data[CONF_LEVEL] == LEVEL_FAST
    reload.assert_not_awaited()

    # 4. A restart restores the entity-owned values, not the entry seed.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert DOMAIN not in hass.data
    stored = rs.async_get(hass).last_states
    serialized = [
        (stored[entity_id].state, stored[entity_id].extra_data.as_dict())
        for entity_id in set(ids.values())
    ]
    mock_restore_cache_with_extra_data(hass, serialized)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert manager.dt_min == DT_MIN[LEVEL_SLOW]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_SLOW]
    assert manager.level == LEVEL_SLOW
    assert float(hass.states.get(ids["dt_min"]).state) == DT_MIN[LEVEL_SLOW]
    assert (
        float(hass.states.get(ids["error_threshold"]).state)
        == ERROR_THRESHOLD[LEVEL_SLOW]
    )


async def test_legacy_level_is_not_reapplied_after_restoration(
    hass, fake_api, monkeypatch
):
    """Task 7.2: once the entities have states, the legacy seed is inert.

    The core entry still carries a legacy level, but the parameter entities have
    saved states: a restart must restore those states, not re-seed from the
    legacy level.
    """
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "chambre")
    hass.config_entries.async_update_entry(
        core, data={**core.data, CONF_LEVEL: LEVEL_SLOW}
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: core.unique_id,
            CONF_ENABLED: True,
            CONF_STOP_MODE: "off",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    ids = control_ids(hass, core.unique_id)

    # The user moves the two parameters off every named pair.
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": ids["dt_min"], "value": 45},
        blocking=True,
    )
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": ids["error_threshold"], "value": 25},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.level == LEVEL_PERSONNALISE

    # A restart restores the entity states, so the legacy slow level does not
    # come back.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    stored = rs.async_get(hass).last_states
    serialized = [
        (stored[entity_id].state, stored[entity_id].extra_data.as_dict())
        for entity_id in set(ids.values())
    ]
    mock_restore_cache_with_extra_data(hass, serialized)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert manager.dt_min == 45
    assert manager.error_threshold == 25
    assert manager.level == LEVEL_PERSONNALISE


@pytest.mark.parametrize("in_options", [False, True])
async def test_global_only_coverage_seeds_legacy_core_level(
    hass, fake_api, monkeypatch, in_options
):
    """Issue #9: a thermostat covered only by the global entry inherits its legacy core level."""
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "chambre")
    handover = {
        "use_auto_start_stop_feature": False,
        "auto_start_stop_migrated_by": DOMAIN,
        CONF_LEVEL: LEVEL_FAST,
    }
    if in_options:
        hass.config_entries.async_update_entry(core, options=handover)
    else:
        hass.config_entries.async_update_entry(core, data={**core.data, **handover})

    # Global entry as created by the config flow: only enable and stop_mode, no level.
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENABLED: True, CONF_STOP_MODE: "off"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    ids = control_ids(hass, core.unique_id)

    assert manager.level == LEVEL_FAST
    assert manager.dt_min == DT_MIN[LEVEL_FAST]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_FAST]
    assert hass.states.get(ids["level"]).state == LEVEL_FAST
    assert float(hass.states.get(ids["dt_min"]).state) == DT_MIN[LEVEL_FAST]
    assert (
        float(hass.states.get(ids["error_threshold"]).state)
        == ERROR_THRESHOLD[LEVEL_FAST]
    )

    # Once the user changes the level, a restart keeps the saved entity state
    # and does not re-seed from the legacy core level.
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": ids["level"], "option": LEVEL_SLOW},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.level == LEVEL_SLOW

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    stored = rs.async_get(hass).last_states
    serialized = [
        (stored[entity_id].state, stored[entity_id].extra_data.as_dict())
        for entity_id in set(ids.values())
    ]
    mock_restore_cache_with_extra_data(hass, serialized)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()

    assert manager.level == LEVEL_SLOW
    assert manager.dt_min == DT_MIN[LEVEL_SLOW]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_SLOW]
    assert hass.states.get(ids["level"]).state == LEVEL_SLOW


async def test_global_only_seeds_legacy_level_when_manager_attaches_before_entities(
    hass, fake_api, monkeypatch
):
    """Manager attached before entity creation (e.g. waiting for core cleanup) still seeds."""
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "salon")
    hass.config_entries.async_update_entry(
        core,
        data={
            **core.data,
            "use_auto_start_stop_feature": False,
            "auto_start_stop_migrated_by": DOMAIN,
            CONF_LEVEL: LEVEL_FAST,
            "auto_start_stop_entity_ids": {
                "switch": "switch.salon_enable_auto_start_stop",
                "select": "select.salon_auto_start_stop_stop_mode",
            },
        },
    )
    # Simulate the core switch still occupying its historical ID during setup.
    registry = er.async_get(hass)
    core_switch = registry.async_get_or_create(
        "switch",
        VT_DOMAIN,
        f"{core.unique_id}_enable_auto_start_stop",
        config_entry=core,
        suggested_object_id="salon_enable_auto_start_stop",
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENABLED: True, CONF_STOP_MODE: "off"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # Attach the manager before the plugin entities can be created.
    manager = attach_managers(hass, fake_api, [core])[0]
    await hass.async_block_till_done()
    assert manager.controls_ready is False

    # Core removes its legacy switch -> plugin creates its five entities.
    registry.async_remove(core_switch.entity_id)
    await hass.async_block_till_done()

    ids = control_ids(hass, core.unique_id)
    assert manager.controls_ready is True
    assert manager.level == LEVEL_FAST
    assert manager.dt_min == DT_MIN[LEVEL_FAST]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_FAST]
    assert hass.states.get(ids["level"]).state == LEVEL_FAST
    assert float(hass.states.get(ids["dt_min"]).state) == DT_MIN[LEVEL_FAST]
    assert (
        float(hass.states.get(ids["error_threshold"]).state)
        == ERROR_THRESHOLD[LEVEL_FAST]
    )


async def test_partial_restore_entity_state_does_not_clobber_parameter_seeds(
    hass, monkeypatch
):
    """A manager reconciling switch/select early must not pre-fill parameter bridge with defaults."""
    from custom_components.vtherm_auto_start_stop.number import (
        AutoStartStopDtMinNumber,
        AutoStartStopErrorThresholdNumber,
    )
    from custom_components.vtherm_auto_start_stop.registry import control_state

    core = register_core_entry(hass, "bureau")
    hass.config_entries.async_update_entry(
        core, data={**core.data, CONF_LEVEL: LEVEL_FAST}
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENABLED: True, CONF_STOP_MODE: "off"},
    )
    entry.add_to_hass(hass)
    hass.data[DOMAIN] = {DATA_ENTRIES: {entry.entry_id: dict(entry.data)}}

    runtime = runtime_for(hass, core)
    from custom_components.vtherm_auto_start_stop.manager import AutoStartStopManager

    manager = AutoStartStopManager(runtime, hass)
    state = control_state(hass, core.unique_id)
    state.enabled, state.stop_mode = True, "off"
    # Switch and stop-mode select restored before the two parameter numbers.
    manager.post_init(runtime.entry_infos)
    assert state.dt_min is None
    assert state.error_threshold is None
    assert state.level is None

    for idx, cls in enumerate(
        (AutoStartStopDtMinNumber, AutoStartStopErrorThresholdNumber)
    ):
        entity = cls(hass, entry, core.unique_id)
        entity.hass = hass
        entity.entity_id = f"number.bureau_{idx}"
        monkeypatch.setattr(entity, "async_write_ha_state", lambda: None)
        await entity.async_added_to_hass()
        await entity.async_will_remove_from_hass()

    assert manager.level == LEVEL_FAST
    assert manager.dt_min == DT_MIN[LEVEL_FAST]
    assert manager.error_threshold == ERROR_THRESHOLD[LEVEL_FAST]
