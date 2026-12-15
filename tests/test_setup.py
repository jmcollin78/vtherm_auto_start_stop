"""Integration setup and factory registration (tasks 1.1, 1.3)."""

from __future__ import annotations

import asyncio
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import event as ha_event
from homeassistant.helpers.dispatcher import async_dispatcher_send
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockModule,
    mock_integration,
    mock_platform,
)

from custom_components.vtherm_auto_start_stop.const import (
    CONF_ENABLED,
    CONF_ENTITY_IDS_ADOPTED,
    CONF_LEVEL,
    CONF_STOP_MODE,
    CONF_VTHERM_UNIQUE_ID,
    DATA_FACTORY_REGISTERED,
    DATA_PENDING_ENSURE,
    DOMAIN,
    DASHBOARD_DOMAIN,
    DASHBOARD_VERSION,
    ENTITY_ENABLE_SUFFIX,
    ENTITY_STOP_MODE_SUFFIX,
    LEVEL_FAST,
    LEVEL_SLOW,
    MANAGER_NAME,
    STATIC_URL,
    STOP_MODE_OFF,
    STOP_MODE_DRY,
    STOP_MODE_FAN_ONLY,
    VT_DOMAIN,
)
from custom_components.vtherm_auto_start_stop.factory import (
    AutoStartStopManagerFactory,
    register_factory,
    unregister_factory,
)
from tests.conftest import FakeThermostat


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):  # noqa: PT004
    return enable_custom_integrations


@pytest.fixture(autouse=True)
def mock_versatile_thermostat(hass):
    """Satisfy the declared dependency so the plugin can load."""
    mock_integration(hass, MockModule("versatile_thermostat"))
    mock_platform(hass, "versatile_thermostat.config_flow", None)
    return None


class FakeAPI:
    """The slice of ``VThermAPI`` the registration uses."""

    def __init__(self) -> None:
        self.managers: dict = {}
        self.register_calls = 0
        self.unregister_calls = 0
        self.ui_plugins: dict = {}

    def get_feature_manager(self, name: str):
        return self.managers.get(name)

    def register_feature_manager(self, factory) -> None:
        self.register_calls += 1
        self.managers[factory.name] = factory

    def unregister_feature_manager(self, name: str) -> None:
        self.unregister_calls += 1
        self.managers.pop(name, None)

    def register_ui_plugin(
        self, plugin_id, js_url, dashboard_version, **kwargs
    ) -> None:
        self.ui_plugins[plugin_id] = {
            "js_url": js_url,
            "dashboard_version": dashboard_version,
            "kwargs": kwargs,
        }


@pytest.fixture
def fake_api(hass, monkeypatch):
    """Patch ``VThermAPI.get_vtherm_api`` to return a recording API."""
    import vtherm_api

    api = FakeAPI()
    monkeypatch.setattr(
        vtherm_api.VThermAPI,
        "get_vtherm_api",
        classmethod(lambda cls, hass: api),
    )
    return api


def test_factory_registered_once(hass: HomeAssistant, fake_api, caplog):
    """Task 1.3: the registration is idempotent and logged."""
    with caplog.at_level("INFO"):
        register_factory(hass, AutoStartStopManagerFactory(hass))
        register_factory(hass, AutoStartStopManagerFactory(hass))

    assert fake_api.register_calls == 1
    assert fake_api.managers[MANAGER_NAME].name == MANAGER_NAME
    assert hass.data[DOMAIN][DATA_FACTORY_REGISTERED] is True
    assert "registered under the stable name" in caplog.text


def test_registration_is_skipped_without_the_api(hass: HomeAssistant, monkeypatch):
    """The plugin must not crash when the core is not loaded yet."""
    import vtherm_api

    monkeypatch.setattr(
        vtherm_api.VThermAPI,
        "get_vtherm_api",
        classmethod(lambda cls, hass: None),
    )
    register_factory(hass, AutoStartStopManagerFactory(hass))
    assert hass.data[DOMAIN].get(DATA_FACTORY_REGISTERED) is None


def test_unregister_removes_the_factory(hass: HomeAssistant, fake_api):
    register_factory(hass, AutoStartStopManagerFactory(hass))
    unregister_factory(hass)
    assert fake_api.unregister_calls == 1
    assert MANAGER_NAME not in fake_api.managers
    assert hass.data[DOMAIN][DATA_FACTORY_REGISTERED] is False


@pytest.fixture
def http_mock(hass, monkeypatch):
    """Give ``hass.http`` a recording ``async_register_static_paths``."""
    http = SimpleNamespace(
        async_register_static_paths=AsyncMock(return_value=None),
    )
    monkeypatch.setattr(hass, "http", http, raising=False)
    return http


@pytest.fixture
def dashboard_loaded(hass):
    """Pretend the dashboard is loaded, as Home Assistant would report it."""
    hass.config.components.add(DASHBOARD_DOMAIN)
    return None


async def test_dashboard_present_registers_static_path_and_plugin(
    hass: HomeAssistant, fake_api, http_mock, dashboard_loaded
):
    """Task 1.3: both happen when the dashboard is loaded, silently."""
    from custom_components.vtherm_auto_start_stop import async_setup

    assert await async_setup(hass, {})
    await hass.async_block_till_done()

    http_mock.async_register_static_paths.assert_awaited_once()
    paths = http_mock.async_register_static_paths.call_args.args[0]
    assert len(paths) == 1
    assert paths[0].url_path == STATIC_URL
    assert paths[0].cache_headers is False

    assert DOMAIN in fake_api.ui_plugins
    declaration = fake_api.ui_plugins[DOMAIN]
    assert declaration["js_url"].startswith(f"{STATIC_URL}/")
    assert f"?v=" in declaration["js_url"]
    assert declaration["dashboard_version"] == DASHBOARD_VERSION
    assert declaration["kwargs"]["load_after"] == [MANAGER_NAME]


async def test_dashboard_absent_skips_static_path_and_plugin(
    hass: HomeAssistant, fake_api, http_mock, caplog
):
    """Task 1.3: nothing is registered, and nothing is logged."""
    from custom_components.vtherm_auto_start_stop import async_setup

    with caplog.at_level("WARNING"):
        assert await async_setup(hass, {})
        await hass.async_block_till_done()

    http_mock.async_register_static_paths.assert_not_awaited()
    assert fake_api.ui_plugins == {}
    assert "vtherm_dashboard" not in caplog.text
    assert caplog.records == []


async def test_integration_loads(hass: HomeAssistant, fake_api):
    """Task 1.1: the integration sets up and tears down cleanly."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_LEVEL: LEVEL_SLOW,
            CONF_STOP_MODE: STOP_MODE_OFF,
            CONF_ENABLED: True,
        },
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert MANAGER_NAME in fake_api.managers

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert MANAGER_NAME not in fake_api.managers
    assert hass.data.get(DOMAIN) is None


async def test_entry_values_are_recorded(hass: HomeAssistant, fake_api):
    """The entries registry holds the values the resolution consumes."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_LEVEL: LEVEL_SLOW,
            CONF_STOP_MODE: STOP_MODE_OFF,
            CONF_ENABLED: True,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.data[DOMAIN]["entries"][entry.entry_id] == {
        CONF_LEVEL: LEVEL_SLOW,
        CONF_STOP_MODE: STOP_MODE_OFF,
        CONF_ENABLED: True,
    }


async def test_dedicated_personnalise_exposes_custom_dtmin(
    hass: HomeAssistant, fake_api, monkeypatch
):
    """A dedicated personnalise entry feeds the custom values to the manager."""
    from custom_components.vtherm_auto_start_stop.const import (
        ATTR_DTMIN,
        CONF_DT_MIN,
        CONF_ERROR_THRESHOLD,
        LEVEL_PERSONNALISE,
        MANAGER_ATTRIBUTES_KEY,
    )

    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "local")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: core.unique_id,
            CONF_LEVEL: LEVEL_PERSONNALISE,
            CONF_STOP_MODE: STOP_MODE_OFF,
            CONF_ENABLED: True,
            CONF_DT_MIN: 45,
            CONF_ERROR_THRESHOLD: 25,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    runtime = runtime_for(hass, core)
    manager = fake_api.managers[MANAGER_NAME].create(runtime)
    manager.post_init(runtime.entry_infos)
    await hass.async_block_till_done()
    assert manager.is_configured is True

    attributes: dict = {}
    manager.add_custom_attributes(attributes)
    section = attributes[MANAGER_ATTRIBUTES_KEY]
    assert section[ATTR_DTMIN] == 45
    assert section["auto_start_stop_level"] == LEVEL_PERSONNALISE
    assert section["auto_start_stop_accumulated_error_threshold"] == 25


def register_core_entry(hass, unique_id):
    entry = MockConfigEntry(
        domain=VT_DOMAIN,
        unique_id=unique_id,
        data={"thermostat_type": "thermostat_over_climate"},
    )
    entry.add_to_hass(hass)
    return entry


def runtime_for(hass, core_entry):
    runtime = FakeThermostat(hass, core_entry.unique_id or core_entry.entry_id)
    runtime.entry_infos = dict(core_entry.data)
    return runtime


@pytest.mark.parametrize("global_enabled", [False, True])
@pytest.mark.parametrize("entry_id_identity", [False, True])
async def test_global_option_changes_preserve_dedicated_overrides(
    hass, fake_api, monkeypatch, global_enabled, entry_id_identity
):
    """Initialization defaults never reload or reset existing thermostats."""
    local_core = register_core_entry(hass, "local")
    other_core = register_core_entry(hass, "other")
    target_uid = local_core.unique_id
    if entry_id_identity:
        target_uid = local_core.entry_id
        for core in (local_core, other_core):
            hass.config_entries.async_update_entry(core, unique_id=None)
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    global_entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_LEVEL: LEVEL_SLOW,
            CONF_STOP_MODE: STOP_MODE_OFF,
            CONF_ENABLED: global_enabled,
        },
    )
    local_entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: target_uid,
            CONF_LEVEL: LEVEL_SLOW,
            CONF_STOP_MODE: STOP_MODE_OFF,
            CONF_ENABLED: not global_enabled,
        },
    )
    for entry in (global_entry, local_entry):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    factory = fake_api.managers[MANAGER_NAME]
    for enabled in (global_enabled, not global_enabled, global_enabled):
        reload.reset_mock()
        hass.config_entries.async_update_entry(
            global_entry, options={CONF_ENABLED: enabled}
        )
        await hass.async_block_till_done()
        for core, expected in (
            (local_core, global_enabled),
            (other_core, global_enabled),
        ):
            runtime = runtime_for(hass, core)
            assert factory.supports(runtime)
            manager = factory.create(runtime)
            manager.post_init(runtime.entry_infos)
            assert manager.enabled is expected


async def test_dedicated_core_entry_id_reload_targets_only_its_thermostat(
    hass, fake_api, monkeypatch
):
    core = register_core_entry(hass, "local")
    register_core_entry(hass, "other")
    hass.config_entries.async_update_entry(core, unique_id=None)
    local = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: core.entry_id, CONF_ENABLED: False},
    )
    local.add_to_hass(hass)
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    reload.reset_mock()
    hass.config_entries.async_update_entry(local, options={CONF_LEVEL: LEVEL_FAST})
    await hass.async_block_till_done()
    # An entry change re-resolves the managers; it never reloads the thermostat.
    reload.assert_not_awaited()
    assert local.entry_id in hass.data[DOMAIN]["entries"]
    factory = fake_api.managers[MANAGER_NAME]
    runtime = runtime_for(hass, core)
    assert factory.supports(runtime)


@pytest.mark.parametrize("enabled", [False, True])
async def test_removing_dedicated_entry_restores_global(
    hass, fake_api, monkeypatch, enabled
):
    core = register_core_entry(hass, "local")
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    global_entry = MockConfigEntry(domain=DOMAIN, data={CONF_ENABLED: enabled})
    local_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: core.unique_id, CONF_ENABLED: enabled},
        options={CONF_ENABLED: not enabled},
    )
    for entry in (global_entry, local_entry):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reload.reset_mock()

    assert await hass.config_entries.async_remove(local_entry.entry_id)
    await hass.async_block_till_done()

    reload.assert_not_awaited()
    assert local_entry.entry_id not in hass.data[DOMAIN]["entries"]
    factory = fake_api.managers[MANAGER_NAME]
    runtime = runtime_for(hass, core)
    assert factory.supports(runtime)
    manager = factory.create(runtime)
    manager.post_init(runtime.entry_infos)
    assert manager.enabled is enabled


@pytest.mark.parametrize("remove", [False, True])
async def test_global_changes_refresh_partially_overridden_thermostats(
    hass, fake_api, monkeypatch, remove
):
    local_core = register_core_entry(hass, "local")
    other_core = register_core_entry(hass, "other")
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    global_entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_ENABLED: True, CONF_LEVEL: LEVEL_FAST}
    )
    local_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: local_core.unique_id, CONF_ENABLED: False},
    )
    for entry in (global_entry, local_entry):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reload.reset_mock()

    if remove:
        assert await hass.config_entries.async_remove(global_entry.entry_id)
    else:
        hass.config_entries.async_update_entry(
            global_entry, options={CONF_LEVEL: LEVEL_SLOW}
        )
    await hass.async_block_till_done()

    factory = fake_api.managers[MANAGER_NAME]
    local_runtime = runtime_for(hass, local_core)
    assert factory.supports(local_runtime)
    assert factory.supports(runtime_for(hass, other_core)) is (not remove)
    manager = factory.create(local_runtime)
    manager.post_init(local_runtime.entry_infos)
    # Adding or removing an entry never resets a control that already holds a
    # live value: the enable state and the level keep what they were seeded
    # with when the global entry first covered the thermostat.
    assert manager.enabled is True
    assert manager._algorithm.level == LEVEL_FAST


async def test_parameter_entries_preserve_global_controls_and_entity_choices(
    hass, fake_api, monkeypatch
):
    """Parameter entries neither own nor reset globally supplied controls."""
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    core = register_core_entry(hass, "local")
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    global_entry = MockConfigEntry(domain=DOMAIN, data={CONF_ENABLED: False})
    global_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(global_entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    switch_uid = f"{core.unique_id}_{ENTITY_ENABLE_SUFFIX}"
    select_uid = f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
    assert registry.async_get_entity_id("switch", DOMAIN, switch_uid) is not None
    assert registry.async_get_entity_id("select", DOMAIN, select_uid) is not None

    runtime = runtime_for(hass, core)
    manager = fake_api.managers[MANAGER_NAME].create(runtime)
    manager.post_init(runtime.entry_infos)
    data = {
        CONF_VTHERM_UNIQUE_ID: core.unique_id,
        CONF_LEVEL: LEVEL_SLOW,
        CONF_STOP_MODE: STOP_MODE_OFF,
        CONF_ENABLED: False,
    }
    local_entry = MockConfigEntry(domain=DOMAIN, data=data)
    local_entry.add_to_hass(hass)
    existing_select = registry.async_get_or_create(
        "select",
        DOMAIN,
        select_uid,
        config_entry=local_entry,
        suggested_object_id="existing_auto_start_stop",
    )
    existing_switch = registry.async_get_or_create(
        "switch",
        DOMAIN,
        switch_uid,
        config_entry=local_entry,
        suggested_object_id="existing_enable_auto_start_stop",
    )
    assert await hass.config_entries.async_setup(local_entry.entry_id)
    await hass.async_block_till_done()

    switch_id = registry.async_get_entity_id("switch", DOMAIN, switch_uid)
    select_id = registry.async_get_entity_id("select", DOMAIN, select_uid)
    assert manager.enabled is False
    assert manager.stop_mode == STOP_MODE_OFF
    assert switch_id == existing_switch.entity_id
    assert select_id == existing_select.entity_id
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(select_id).state == STOP_MODE_OFF
    # The global entry owns all five controls of the covered thermostat.
    owned = {
        item.entity_id
        for item in er.async_entries_for_config_entry(registry, global_entry.entry_id)
    }
    assert {switch_id, select_id} <= owned
    assert len(owned) == 5

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": select_id, "option": STOP_MODE_FAN_ONLY},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.enabled is False
    assert manager.stop_mode == STOP_MODE_FAN_ONLY
    assert local_entry.options == {}
    assert hass.data[DOMAIN]["entries"][local_entry.entry_id][CONF_ENABLED] is False
    assert hass.data[DOMAIN]["entries"][global_entry.entry_id][CONF_ENABLED] is False
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY

    async def reload_manager(entry_id):
        manager.post_init(runtime.entry_infos)
        return True

    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(side_effect=reload_manager)
    )
    hass.config_entries.async_update_entry(
        local_entry,
        options={CONF_ENABLED: False, CONF_STOP_MODE: STOP_MODE_OFF},
    )
    await hass.async_block_till_done()
    assert manager.enabled is False
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY

    assert await hass.config_entries.async_unload(local_entry.entry_id)
    assert await hass.config_entries.async_setup(local_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("select", DOMAIN, select_uid) == select_id
    assert registry.async_get_entity_id("switch", DOMAIN, switch_uid) == switch_id
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY
    assert manager.enabled is False
    assert manager.stop_mode == STOP_MODE_FAN_ONLY

    hass.config_entries.async_update_entry(
        local_entry, options={CONF_ENABLED: True, CONF_STOP_MODE: STOP_MODE_DRY}
    )
    await hass.async_block_till_done()
    assert manager.enabled is False
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY

    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": switch_id},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.enabled is False
    assert local_entry.options[CONF_STOP_MODE] == STOP_MODE_DRY
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY

    assert await hass.config_entries.async_remove(local_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY
    assert hass.states.get(switch_id).state == "off"

    replacement = MockConfigEntry(domain=DOMAIN, data=data)
    replacement.add_to_hass(hass)
    assert await hass.config_entries.async_setup(replacement.entry_id)
    await hass.async_block_till_done()
    switch_id = registry.async_get_entity_id("switch", DOMAIN, switch_uid)
    select_id = registry.async_get_entity_id("select", DOMAIN, select_uid)
    assert switch_id is not None
    assert select_id is not None
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(select_id).state == STOP_MODE_FAN_ONLY
    assert len(er.async_entries_for_config_entry(registry, global_entry.entry_id)) == 5
    assert er.async_entries_for_config_entry(registry, replacement.entry_id) == []


@pytest.mark.parametrize("enabled", [False, True])
async def test_upgrade_reuses_owned_plugin_controls_without_core_history(
    hass, fake_api, monkeypatch, enabled
):
    """Setup preserves the select and settings and never touches other owners."""
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "local")
    local = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: core.unique_id,
            CONF_ENABLED: not enabled,
            CONF_STOP_MODE: STOP_MODE_OFF,
        },
        options={CONF_ENABLED: enabled, CONF_STOP_MODE: STOP_MODE_DRY},
    )
    other = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: "other"},
        disabled_by=ConfigEntryDisabler.USER,
    )
    local.add_to_hass(hass)
    other.add_to_hass(hass)
    registry = er.async_get(hass)
    switch_uid = f"{core.unique_id}_{ENTITY_ENABLE_SUFFIX}"
    legacy = registry.async_get_or_create(
        "switch",
        DOMAIN,
        switch_uid,
        config_entry=local,
    )
    core_switch = registry.async_get_or_create(
        "switch",
        VT_DOMAIN,
        switch_uid,
        config_entry=core,
    )
    other_switch = registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"other_{ENTITY_ENABLE_SUFFIX}",
        config_entry=other,
    )
    select_uid = f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
    existing_select = registry.async_get_or_create(
        "select",
        DOMAIN,
        select_uid,
        config_entry=local,
        suggested_object_id="user_selected_auto_start_stop",
    )
    original_data = dict(local.data)
    original_options = dict(local.options)
    for _ in range(2):
        assert await hass.config_entries.async_setup(local.entry_id)
        runtime = runtime_for(hass, core)
        manager = fake_api.managers[MANAGER_NAME].create(runtime)
        manager.post_init(runtime.entry_infos)
        await hass.async_block_till_done()

        assert registry.async_get(legacy.entity_id).id == legacy.id
        assert registry.async_get(core_switch.entity_id) == core_switch
        assert registry.async_get(other_switch.entity_id) == other_switch
        assert local.data == original_data
        assert local.options == original_options
        assert manager.enabled is enabled
        assert manager.stop_mode == STOP_MODE_DRY
        assert registry.async_get_entity_id("select", DOMAIN, select_uid) == (
            existing_select.entity_id
        )
        assert hass.states.get(existing_select.entity_id).state == STOP_MODE_DRY
        assert hass.states.get(legacy.entity_id).state == ("on" if enabled else "off")
        assert await hass.config_entries.async_unload(local.entry_id)


@pytest.mark.parametrize("custom_ids", [False, True])
@pytest.mark.parametrize("existing_switch", [False, True])
@pytest.mark.parametrize("lookup", ["unique_id", "entry_id", "climate_registry"])
@pytest.mark.parametrize("global_coverage", [False, True])
async def test_historical_ids_preserve_card_services_and_later_user_renames(
    hass, fake_api, monkeypatch, custom_ids, existing_switch, lookup, global_coverage
):
    """Adopt exact core IDs once, including after global-only delegation."""
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    ids = {
        "switch": "switch.thermostat_chambre_enable_auto_start_stop",
        "select": "select.chambre_thermostat_chambre_auto_start_stop_stop_mode",
    }
    if custom_ids:
        ids = {
            "switch": "switch.my_custom_activation",
            "select": "select.my_custom_mode",
        }
    core = register_core_entry(hass, "chambre")
    target_uid = core.unique_id
    registry = er.async_get(hass)
    if lookup != "unique_id":
        target_uid = core.entry_id
        hass.config_entries.async_update_entry(core, unique_id=None)
        if lookup == "climate_registry":
            registry.async_get_or_create(
                "climate",
                VT_DOMAIN,
                target_uid,
                config_entry=core,
                suggested_object_id="thermostat_chambre",
            )
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": ids}
    )
    global_entry = MockConfigEntry(domain=DOMAIN, data={CONF_ENABLED: False})
    if global_coverage:
        global_entry.add_to_hass(hass)

    local = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_VTHERM_UNIQUE_ID: target_uid,
            CONF_ENABLED: False,
            CONF_STOP_MODE: STOP_MODE_DRY,
        },
    )
    local.add_to_hass(hass)
    select_uid = f"{target_uid}_{ENTITY_STOP_MODE_SUFFIX}"
    switch_uid = f"{target_uid}_{ENTITY_ENABLE_SUFFIX}"
    old_select = registry.async_get_or_create(
        "select",
        DOMAIN,
        select_uid,
        config_entry=local,
        suggested_object_id="combined_plugin_test_select",
    )
    old_switch = None
    if existing_switch:
        old_switch = registry.async_get_or_create(
            "switch",
            DOMAIN,
            switch_uid,
            config_entry=local,
            suggested_object_id="earlier_plugin_test_switch",
        )
    if global_coverage:
        assert await hass.config_entries.async_setup(global_entry.entry_id)
    if local.state is not ConfigEntryState.LOADED:
        assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("switch", DOMAIN, switch_uid) == ids["switch"]
    assert registry.async_get_entity_id("select", DOMAIN, select_uid) == ids["select"]
    assert registry.async_get(ids["select"]).id == old_select.id
    if old_switch is not None:
        assert registry.async_get(ids["switch"]).id == old_switch.id

    runtime = runtime_for(hass, core)
    manager = fake_api.managers[MANAGER_NAME].create(runtime)
    manager.post_init(runtime.entry_infos)
    await hass.async_block_till_done()
    card_config = {
        "autoStartStopEnableEntity": ids["switch"],
        "autoStartStopStopModeEntity": ids["select"],
    }
    assert hass.states.get(ids["switch"]).state == "off"
    assert hass.states.get(ids["select"]).state == STOP_MODE_DRY
    assert hass.states.get(ids["select"]).attributes["options"] == [
        STOP_MODE_OFF,
        STOP_MODE_FAN_ONLY,
        STOP_MODE_DRY,
    ]
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": card_config["autoStartStopEnableEntity"]},
        blocking=True,
    )
    await hass.services.async_call(
        "select",
        "select_option",
        {
            "entity_id": card_config["autoStartStopStopModeEntity"],
            "option": STOP_MODE_FAN_ONLY,
        },
        blocking=True,
    )
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": card_config["autoStartStopEnableEntity"]},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert manager.enabled is False
    assert manager.stop_mode == STOP_MODE_FAN_ONLY
    assert hass.states.get(ids["switch"]).state == "off"
    assert hass.states.get(ids["select"]).state == STOP_MODE_FAN_ONLY

    renamed_id = "select.user_renamed_after_migration"
    registry.async_update_entity(ids["select"], new_entity_id=renamed_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(local.entry_id)
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("select", DOMAIN, select_uid) == renamed_id
    assert registry.async_get(renamed_id).id == old_select.id
    assert registry.async_get_entity_id("switch", DOMAIN, switch_uid) == ids["switch"]
    owner = global_entry if global_coverage else local
    assert len(er.async_entries_for_config_entry(registry, owner.entry_id)) == 5


@pytest.mark.parametrize("remembered", [False, True])
@pytest.mark.parametrize("cleanup_before_setup", [False, True])
async def test_core_cleanup_defers_the_whole_pair_and_recovers_deleted_history(
    hass, fake_api, monkeypatch, remembered, cleanup_before_setup
):
    """No suffixes, duplicates or metadata-only thermostat reloads."""
    core = register_core_entry(hass, "pending")
    local = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: core.unique_id, CONF_ENABLED: False},
    )
    local.add_to_hass(hass)
    registry = er.async_get(hass)
    historical = {}
    for domain, suffix in (
        ("switch", "enable_auto_start_stop"),
        ("select", "auto_start_stop_stop_mode"),
    ):
        legacy = registry.async_get_or_create(
            domain,
            VT_DOMAIN,
            f"{core.unique_id}_{suffix}",
            config_entry=core,
            suggested_object_id=f"original_pending_{suffix}",
        )
        historical[domain] = legacy.entity_id
    if remembered:
        hass.config_entries.async_update_entry(
            core, data={**core.data, "auto_start_stop_entity_ids": historical}
        )
    if cleanup_before_setup:
        for entity_id in historical.values():
            registry.async_remove(entity_id)
        await hass.async_block_till_done()
    reload = AsyncMock(return_value=True)
    monkeypatch.setattr(hass.config_entries, "async_reload", reload)
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    reload.reset_mock()
    if not cleanup_before_setup:
        assert er.async_entries_for_config_entry(registry, local.entry_id) == []
        assert not local.data.get(CONF_ENTITY_IDS_ADOPTED)
        registry.async_remove(historical["switch"])
        await hass.async_block_till_done()
        assert er.async_entries_for_config_entry(registry, local.entry_id) == []
        assert hass.states.get(historical["switch"]) is None
        assert hass.states.get(historical["select"]) is None
        registry.async_remove(historical["select"])
        await hass.async_block_till_done()
    rows = er.async_entries_for_config_entry(registry, local.entry_id)
    # The two controls with a core antecedent adopt their historical ID; the
    # level select and the two numbers get their own, since they have none.
    assert (
        registry.async_get_entity_id(
            "switch", DOMAIN, f"{core.unique_id}_{ENTITY_ENABLE_SUFFIX}"
        )
        == historical["switch"]
    )
    assert (
        registry.async_get_entity_id(
            "select", DOMAIN, f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
        )
        == historical["select"]
    )
    assert len(rows) == 5
    assert all(row.options[DOMAIN][CONF_ENTITY_IDS_ADOPTED] for row in rows)
    for row in rows:
        assert hass.states.get(row.entity_id) is not None
    reload.assert_not_awaited()


@pytest.mark.parametrize("domain", ["switch", "select"])
@pytest.mark.parametrize("conflict", ["platform", "owner", "state", "plugin_unique_id"])
async def test_conflicting_identity_fails_setup_without_mutating_either_control(
    hass, fake_api, domain, conflict
):
    core = register_core_entry(hass, "conflict")
    historical = {
        "switch": "switch.historical_activation",
        "select": "select.historical_stop_mode",
    }
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": historical}
    )
    local = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_VTHERM_UNIQUE_ID: core.unique_id, CONF_ENABLED: False},
    )
    local.add_to_hass(hass)
    registry = er.async_get(hass)
    foreign = None
    if conflict == "state":
        hass.states.async_set(historical[domain], "off")
    else:
        platform, owner = VT_DOMAIN, core
        suffix = (
            "enable_auto_start_stop" if domain == "switch" else ENTITY_STOP_MODE_SUFFIX
        )
        if conflict == "platform":
            platform = "unrelated_integration"
        elif conflict == "owner":
            owner = register_core_entry(hass, "foreign")
        else:
            platform = DOMAIN
            owner = MockConfigEntry(
                domain=DOMAIN,
                data={CONF_VTHERM_UNIQUE_ID: "foreign"},
                disabled_by=ConfigEntryDisabler.USER,
            )
            owner.add_to_hass(hass)
            suffix = (
                ENTITY_ENABLE_SUFFIX if domain == "switch" else ENTITY_STOP_MODE_SUFFIX
            )
        foreign = registry.async_get_or_create(
            domain,
            platform,
            f"{core.unique_id}_{suffix}",
            config_entry=owner,
            suggested_object_id=historical[domain].split(".", 1)[1],
        )
    original_data = dict(local.data)
    assert not await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert local.state is ConfigEntryState.SETUP_ERROR
    assert local.data == original_data
    assert er.async_entries_for_config_entry(registry, local.entry_id) == []
    if foreign is not None:
        assert registry.async_get(foreign.entity_id) == foreign
    else:
        assert hass.states.get(historical[domain]).state == "off"
    free_domain = "select" if domain == "switch" else "switch"
    assert registry.async_get(historical[free_domain]) is None


@pytest.mark.parametrize(
    "invalid",
    [[], {"switch": None}, {"select": "switch.wrong"}, {"climate": "climate.wrong"}],
)
async def test_invalid_historical_identity_metadata_fails_explicitly(
    hass, fake_api, invalid
):
    core = register_core_entry(hass, "invalid")
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": invalid}
    )
    local = MockConfigEntry(domain=DOMAIN, data={CONF_VTHERM_UNIQUE_ID: core.unique_id})
    local.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(local.entry_id)
    assert local.state is ConfigEntryState.SETUP_ERROR
    assert er.async_entries_for_config_entry(er.async_get(hass), local.entry_id) == []


@pytest.mark.parametrize("unrelated", ["platform", "owner", "domain", "suffix"])
async def test_unrelated_deleted_history_is_neither_adopted_nor_removed(
    hass, fake_api, monkeypatch, unrelated
):
    monkeypatch.setattr(
        hass.config_entries, "async_reload", AsyncMock(return_value=True)
    )
    core = register_core_entry(hass, "local")
    registry = er.async_get(hass)
    owner, domain, platform = core, "select", VT_DOMAIN
    unique_id = f"{core.unique_id}_auto_start_stop_stop_mode"
    if unrelated == "platform":
        platform = "unrelated_integration"
    elif unrelated == "owner":
        owner = register_core_entry(hass, "other")
    elif unrelated == "domain":
        domain = "sensor"
    else:
        unique_id = f"{core.unique_id}_unrelated_mode"
    foreign = registry.async_get_or_create(
        domain,
        platform,
        unique_id,
        config_entry=owner,
        suggested_object_id="unrelated_historical_control",
    )
    registry.async_remove(foreign.entity_id)
    local = MockConfigEntry(domain=DOMAIN, data={CONF_VTHERM_UNIQUE_ID: core.unique_id})
    local.add_to_hass(hass)
    plugin_uid = f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
    existing = registry.async_get_or_create(
        "select",
        DOMAIN,
        plugin_uid,
        config_entry=local,
        suggested_object_id="keep_existing_plugin_mode",
    )
    assert await hass.config_entries.async_setup(local.entry_id)
    await hass.async_block_till_done()
    assert (
        registry.async_get_entity_id("select", DOMAIN, plugin_uid) == existing.entity_id
    )
    assert not local.data.get(CONF_ENTITY_IDS_ADOPTED)
    assert (
        registry.deleted_entities[(domain, platform, unique_id)].entity_id
        == foreign.entity_id
    )


async def test_pending_core_control_does_not_hide_a_conflict_on_the_other_control(
    hass, fake_api
):
    core = register_core_entry(hass, "pending")
    registry = er.async_get(hass)
    core_switch = registry.async_get_or_create(
        "switch",
        VT_DOMAIN,
        f"{core.unique_id}_enable_auto_start_stop",
        config_entry=core,
        suggested_object_id="pending_core_activation",
    )
    conflicting_select = registry.async_get_or_create(
        "select",
        "unrelated_integration",
        "foreign",
        config_entry=core,
        suggested_object_id="conflicting_stop_mode",
    )
    hass.config_entries.async_update_entry(
        core,
        data={
            **core.data,
            "auto_start_stop_entity_ids": {
                "switch": core_switch.entity_id,
                "select": conflicting_select.entity_id,
            },
        },
    )
    local = MockConfigEntry(domain=DOMAIN, data={CONF_VTHERM_UNIQUE_ID: core.unique_id})
    local.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(local.entry_id)
    assert local.state is ConfigEntryState.SETUP_ERROR
    assert registry.async_get(core_switch.entity_id) == core_switch
    assert registry.async_get(conflicting_select.entity_id) == conflicting_select
    assert er.async_entries_for_config_entry(registry, local.entry_id) == []


async def test_dashboard_constraint_accepts_the_betas(
    hass: HomeAssistant, fake_api, http_mock, dashboard_loaded
):
    """The declared range accepts the pre-release builds of the dashboard.

    The betas of the dashboard are pre-releases (`0.1.0-beta4`), and semver
    orders a pre-release below its release: a plain `>=0.1` lower bound would
    reject every one of them and the dashboard would never load the module. The
    range therefore starts at the pre-release `0.1.0-0`, which accepts all of
    them without naming a particular beta; the upper bound still keeps the next
    major version out.
    """
    from custom_components.vtherm_auto_start_stop import async_setup

    assert await async_setup(hass, {})
    await hass.async_block_till_done()

    constraint = fake_api.ui_plugins[DOMAIN]["dashboard_version"]
    lower, upper = (part.strip() for part in constraint.split(","))
    assert lower.startswith(
        ">=0.1.0-"
    ), "the lower bound must start at a pre-release of 0.1.0"
    assert not lower.startswith(">=0.1.0-beta"), "no particular beta may be pinned"
    assert upper == "<1.0"


async def test_dashboard_absent_skips_static_path_and_plugin(
    hass: HomeAssistant, fake_api, http_mock, caplog
):
    """Task 1.3: nothing is registered, and nothing is logged."""
    from custom_components.vtherm_auto_start_stop import async_setup

    with caplog.at_level("WARNING"):
        assert await async_setup(hass, {})
        await hass.async_block_till_done()

    http_mock.async_register_static_paths.assert_not_awaited()
    assert fake_api.ui_plugins == {}
    assert "vtherm_dashboard" not in caplog.text
    assert caplog.records == []


def _registry_listener_indices(hass: HomeAssistant) -> tuple[int, int]:
    """Return ``(plugin_idx, tracker_idx)`` on ``EVENT_ENTITY_REGISTRY_UPDATED``."""
    listeners = hass.bus._listeners.get(er.EVENT_ENTITY_REGISTRY_UPDATED, [])
    dispatcher = ha_event._KEYED_TRACK_ENTITY_REGISTRY_UPDATED.dispatcher_callable
    plugin_idx = None
    tracker_idx = None
    for idx, (job, _event_filter) in enumerate(listeners):
        target = job.target
        if getattr(target, "__name__", None) == "registry_changed":
            plugin_idx = idx
        elif isinstance(target, partial) and target.func is dispatcher:
            tracker_idx = idx
    assert plugin_idx is not None, "plugin registry_changed listener not registered"
    assert tracker_idx is not None, "HA keyed entity-registry tracker not registered"
    return plugin_idx, tracker_idx


def _create_legacy_core_controls(
    hass: HomeAssistant, core: MockConfigEntry, prefix: str
) -> dict[str, str]:
    """Register legacy core switch and stop-mode select and save them on core."""
    registry = er.async_get(hass)
    historical: dict[str, str] = {}
    for domain, suffix in (
        ("switch", "enable_auto_start_stop"),
        ("select", "auto_start_stop_stop_mode"),
    ):
        legacy = registry.async_get_or_create(
            domain,
            VT_DOMAIN,
            f"{core.unique_id}_{suffix}",
            config_entry=core,
            suggested_object_id=f"{prefix}_{suffix}",
        )
        historical[domain] = legacy.entity_id
    hass.config_entries.async_update_entry(
        core, data={**core.data, "auto_start_stop_entity_ids": historical}
    )
    return historical


def _make_covering_entry(
    core: MockConfigEntry,
    coverage: str,
    *,
    enabled: bool = True,
    stop_mode: str = STOP_MODE_OFF,
    level: str = LEVEL_FAST,
) -> MockConfigEntry:
    """Create a global or dedicated plugin config entry."""
    data = {
        CONF_ENABLED: enabled,
        CONF_STOP_MODE: stop_mode,
        CONF_LEVEL: level,
    }
    if coverage == "dedicated":
        data[CONF_VTHERM_UNIQUE_ID] = core.unique_id
    return MockConfigEntry(domain=DOMAIN, data=data)


@pytest.mark.parametrize("listener_order", ["plugin_first", "tracker_first"])
@pytest.mark.parametrize("remove_order", [("switch", "select"), ("select", "switch")])
@pytest.mark.parametrize("coverage", ["global", "dedicated"])
async def test_handover_preserves_live_states_regardless_of_listener_order(
    hass: HomeAssistant,
    fake_api,
    monkeypatch,
    listener_order,
    remove_order,
    coverage,
):
    """AC-01 & AC-02: all five controls stay live regardless of listener/removal order."""
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    core = register_core_entry(hass, "handover_order")
    historical = _create_legacy_core_controls(hass, core, "custom_handover")
    registry = er.async_get(hass)

    unsub_dummy = None
    if listener_order == "tracker_first":
        unsub_dummy = ha_event.async_track_entity_registry_updated_event(
            hass, "sensor.dummy_tracker_bootstrap", lambda event: None
        )

    entry = _make_covering_entry(core, coverage)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    if listener_order == "plugin_first":
        unsub_dummy = ha_event.async_track_entity_registry_updated_event(
            hass, "sensor.dummy_tracker_bootstrap", lambda event: None
        )

    try:
        plugin_idx, tracker_idx = _registry_listener_indices(hass)
        if listener_order == "plugin_first":
            assert plugin_idx < tracker_idx
        else:
            assert tracker_idx < plugin_idx

        factory = fake_api.managers[MANAGER_NAME]
        runtime = runtime_for(hass, core)
        manager = factory.create(runtime)
        manager.post_init(runtime.entry_infos)
        await hass.async_block_till_done()

        # Removing only the first legacy core entity keeps creation deferred.
        registry.async_remove(historical[remove_order[0]])
        await hass.async_block_till_done()
        assert er.async_entries_for_config_entry(registry, entry.entry_id) == []
        assert hass.states.get(historical["switch"]) is None
        assert hass.states.get(historical["select"]) is None

        # Removing the second completes handover; all 5 controls must be live.
        registry.async_remove(historical[remove_order[1]])
        await hass.async_block_till_done()

        rows = er.async_entries_for_config_entry(registry, entry.entry_id)
        assert len(rows) == 5
        assert all(row.options[DOMAIN][CONF_ENTITY_IDS_ADOPTED] for row in rows)
        assert (
            registry.async_get_entity_id(
                "switch", DOMAIN, f"{core.unique_id}_{ENTITY_ENABLE_SUFFIX}"
            )
            == historical["switch"]
        )
        assert (
            registry.async_get_entity_id(
                "select", DOMAIN, f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
            )
            == historical["select"]
        )
        for row in rows:
            state = hass.states.get(row.entity_id)
            assert state is not None, f"missing live state for {row.entity_id}"
            assert state.state != "unavailable"
        assert hass.states.get(historical["switch"]).state == "on"
        assert hass.states.get(historical["select"]).state == STOP_MODE_OFF
        assert manager.controls_ready is True
        assert manager.enabled is True
        assert manager.stop_mode == STOP_MODE_OFF
    finally:
        if unsub_dummy is not None:
            unsub_dummy()


@pytest.mark.parametrize("queue_mode", ["event_bus_queue", "call_soon_queue"])
@pytest.mark.parametrize("coverage", ["global", "dedicated"])
async def test_handover_survives_queued_back_to_back_core_removals(
    hass: HomeAssistant, fake_api, monkeypatch, queue_mode, coverage
):
    """AC-03: queued/back-to-back removals of both legacy controls leave all 5 live."""
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    core = register_core_entry(hass, "handover_queued")
    historical = _create_legacy_core_controls(hass, core, "queued_handover")
    registry = er.async_get(hass)

    entry = _make_covering_entry(core, coverage)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    unsub_dummy = ha_event.async_track_entity_registry_updated_event(
        hass, "sensor.dummy_tracker_bootstrap", lambda event: None
    )
    try:
        plugin_idx, tracker_idx = _registry_listener_indices(hass)
        assert plugin_idx < tracker_idx

        factory = fake_api.managers[MANAGER_NAME]
        runtime = runtime_for(hass, core)
        manager = factory.create(runtime)
        manager.post_init(runtime.entry_infos)
        await hass.async_block_till_done()

        if queue_mode == "event_bus_queue":

            @callback
            def _remove_both(_event) -> None:
                # Runs while EventBus._dispatching is True, queuing both removals
                # in EventBus._event_queue before draining.
                registry.async_remove(historical["switch"])
                registry.async_remove(historical["select"])

            unsub_outer = hass.bus.async_listen(
                "test_trigger_core_cleanup", _remove_both
            )
            try:
                hass.bus.async_fire_internal("test_trigger_core_cleanup")
            finally:
                unsub_outer()
        else:
            # Simulate a Home Assistant release that schedules remove dispatches
            # onto the event loop via call_soon after removing both registry rows.
            bus_cls = type(hass.bus)
            real_fire = bus_cls.async_fire_internal

            @callback
            def _deferred_fire(
                self, event_type, event_data=None, *args, **kwargs
            ) -> None:
                if event_type == er.EVENT_ENTITY_REGISTRY_UPDATED:
                    hass.loop.call_soon(
                        real_fire, self, event_type, event_data, *args, **kwargs
                    )
                else:
                    real_fire(self, event_type, event_data, *args, **kwargs)

            with monkeypatch.context() as mp:
                mp.setattr(bus_cls, "async_fire_internal", _deferred_fire)
                registry.async_remove(historical["switch"])
                registry.async_remove(historical["select"])
            # Flush the tick that dispatches both queued remove events before
            # async_block_till_done() flushes the deferred _run_deferred_ensure
            # callback and all spawned entity-addition tasks.
            await asyncio.sleep(0)

        await hass.async_block_till_done()

        rows = er.async_entries_for_config_entry(registry, entry.entry_id)
        assert len(rows) == 5
        assert all(row.options[DOMAIN][CONF_ENTITY_IDS_ADOPTED] for row in rows)
        assert (
            registry.async_get_entity_id(
                "switch", DOMAIN, f"{core.unique_id}_{ENTITY_ENABLE_SUFFIX}"
            )
            == historical["switch"]
        )
        assert (
            registry.async_get_entity_id(
                "select", DOMAIN, f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
            )
            == historical["select"]
        )
        for row in rows:
            state = hass.states.get(row.entity_id)
            assert state is not None, f"missing live state for {row.entity_id}"
            assert state.state != "unavailable"
        assert manager.controls_ready is True
    finally:
        unsub_dummy()


@pytest.mark.parametrize("other_entry_loaded", [False, True])
async def test_unload_cancels_pending_deferred_handover_creation(
    hass: HomeAssistant, fake_api, caplog, other_entry_loaded
):
    """AC-05: unloading before the deferred callback runs creates no controls or errors."""
    core = register_core_entry(hass, "unload_race")
    historical = _create_legacy_core_controls(hass, core, "unload_race")
    registry = er.async_get(hass)

    entry = _make_covering_entry(core, "dedicated")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    other_entry = None
    if other_entry_loaded:
        other_core = register_core_entry(hass, "other_loaded")
        other_entry = _make_covering_entry(other_core, "dedicated")
        other_entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(other_entry.entry_id)
    await hass.async_block_till_done()

    # Remove both legacy core entities, scheduling DATA_PENDING_ENSURE, then
    # immediately unload WITHOUT awaiting async_block_till_done().
    registry.async_remove(historical["switch"])
    registry.async_remove(historical["select"])
    assert hass.data[DOMAIN].get(DATA_PENDING_ENSURE) is not None

    with caplog.at_level("WARNING"):
        caplog.clear()
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

    assert er.async_entries_for_config_entry(registry, entry.entry_id) == []
    assert registry.async_get(historical["switch"]) is None
    assert registry.async_get(historical["select"]) is None
    assert hass.states.get(historical["switch"]) is None
    assert hass.states.get(historical["select"]) is None
    if not other_entry_loaded:
        assert hass.data.get(DOMAIN) is None
    else:
        assert hass.data[DOMAIN].get(DATA_PENDING_ENSURE) is None
        assert other_entry.state is ConfigEntryState.LOADED
    assert caplog.records == []


async def test_burst_and_unrelated_removals_after_handover_are_idempotent(
    hass: HomeAssistant, fake_api, monkeypatch
):
    """AC-06: burst/unrelated removals coalesce into one no-op call and preserve state."""
    import custom_components.vtherm_auto_start_stop as integration
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    core = register_core_entry(hass, "burst_idempotent")
    historical = _create_legacy_core_controls(hass, core, "burst_idempotent")
    registry = er.async_get(hass)

    entry = _make_covering_entry(core, "global", enabled=True, stop_mode=STOP_MODE_DRY)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    factory = fake_api.managers[MANAGER_NAME]
    runtime = runtime_for(hass, core)
    manager = factory.create(runtime)
    manager.post_init(runtime.entry_infos)
    await hass.async_block_till_done()

    registry.async_remove(historical["switch"])
    registry.async_remove(historical["select"])
    await hass.async_block_till_done()

    renamed_select = "select.user_renamed_burst_stop_mode"
    registry.async_update_entity(historical["select"], new_entity_id=renamed_select)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": historical["switch"]}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(historical["switch"]).state == "off"
    assert hass.states.get(renamed_select).state == STOP_MODE_DRY

    unrelated_ids = [
        registry.async_get_or_create(
            "sensor",
            "unrelated_integration",
            f"unrelated_uid_{i}",
            suggested_object_id=f"unrelated_{i}",
        ).entity_id
        for i in range(5)
    ]

    ensure_calls = 0
    real_ensure = integration.ensure_all_entities

    def spy_ensure(hass_arg):
        nonlocal ensure_calls
        ensure_calls += 1
        return real_ensure(hass_arg)

    monkeypatch.setattr(integration, "ensure_all_entities", spy_ensure)

    for entity_id in unrelated_ids:
        registry.async_remove(entity_id)
    await hass.async_block_till_done()

    assert ensure_calls == 1
    rows = er.async_entries_for_config_entry(registry, entry.entry_id)
    assert len(rows) == 5
    assert (
        registry.async_get_entity_id(
            "select", DOMAIN, f"{core.unique_id}_{ENTITY_STOP_MODE_SUFFIX}"
        )
        == renamed_select
    )
    assert hass.states.get(historical["switch"]).state == "off"
    assert hass.states.get(renamed_select).state == STOP_MODE_DRY
    for row in rows:
        assert hass.states.get(row.entity_id) is not None


async def test_handover_without_attached_manager_publishes_unavailable_states_then_recovers(
    hass: HomeAssistant, fake_api, monkeypatch
):
    """AC-07: handover without a manager publishes unavailable states, then recovers."""
    import custom_components.vtherm_auto_start_stop.manager as manager_module

    monkeypatch.setattr(manager_module, "async_dispatcher_send", async_dispatcher_send)
    core = register_core_entry(hass, "no_manager_yet")
    historical = _create_legacy_core_controls(hass, core, "no_manager_yet")
    registry = er.async_get(hass)

    entry = _make_covering_entry(
        core, "global", enabled=True, stop_mode=STOP_MODE_FAN_ONLY
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    unsub_dummy = ha_event.async_track_entity_registry_updated_event(
        hass, "sensor.dummy_tracker_bootstrap", lambda event: None
    )
    try:
        plugin_idx, tracker_idx = _registry_listener_indices(hass)
        assert plugin_idx < tracker_idx

        registry.async_remove(historical["switch"])
        registry.async_remove(historical["select"])
        await hass.async_block_till_done()

        rows = er.async_entries_for_config_entry(registry, entry.entry_id)
        assert len(rows) == 5
        for row in rows:
            state = hass.states.get(row.entity_id)
            assert state is not None, f"missing state for {row.entity_id}"
            assert state.state == "unavailable"

        # Now attach the manager and verify all 5 controls transition to available.
        factory = fake_api.managers[MANAGER_NAME]
        runtime = runtime_for(hass, core)
        manager = factory.create(runtime)
        manager.post_init(runtime.entry_infos)
        await hass.async_block_till_done()

        for row in rows:
            state = hass.states.get(row.entity_id)
            assert state is not None
            assert state.state != "unavailable"
        assert hass.states.get(historical["switch"]).state == "on"
        assert hass.states.get(historical["select"]).state == STOP_MODE_FAN_ONLY
        assert manager.controls_ready is True
    finally:
        unsub_dummy()


async def test_deferred_handover_logs_dynamic_identity_conflict_without_crashing(
    hass: HomeAssistant, fake_api, caplog
):
    """AC-08: dynamic post-setup identity conflict logs ERROR without crashing."""
    core = register_core_entry(hass, "dynamic_conflict")
    historical = _create_legacy_core_controls(hass, core, "dynamic_conflict")
    registry = er.async_get(hass)

    entry = _make_covering_entry(core, "dedicated")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert er.async_entries_for_config_entry(registry, entry.entry_id) == []

    # Remove the first legacy core entity, then let an unrelated integration
    # occupy its historical entity_id before core cleanup completes.
    registry.async_remove(historical["switch"])
    await hass.async_block_till_done()
    foreign = registry.async_get_or_create(
        "switch",
        "unrelated_integration",
        "foreign_dynamic_uid",
        suggested_object_id=historical["switch"].split(".", 1)[1],
    )
    assert foreign.entity_id == historical["switch"]

    with caplog.at_level("ERROR"):
        registry.async_remove(historical["select"])
        await hass.async_block_till_done()

    assert any(
        record.levelname == "ERROR"
        and "Could not create auto start/stop entities after registry removal"
        in record.getMessage()
        for record in caplog.records
    )
    assert registry.async_get(historical["switch"]) == foreign
    assert er.async_entries_for_config_entry(registry, entry.entry_id) == []
    assert hass.data[DOMAIN].get(DATA_PENDING_ENSURE) is None
