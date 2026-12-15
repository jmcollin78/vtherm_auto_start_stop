"""The VTherm auto start/stop integration.

One integration, two entry shapes: a single optional **global** entry providing
installation-wide defaults, and per-thermostat **dedicated** overrides.
The integration registers a feature-manager factory through
``vtherm_api``; the core then instantiates one manager per eligible thermostat,
refreshes it each cycle and resolves it as the auto-start/stop decision owner.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from vtherm_api import VThermAPI
from vtherm_api.log_collector import get_vtherm_logger

from .const import (
    DASHBOARD_DOMAIN,
    DASHBOARD_VERSION,
    DATA_ENTRIES,
    DATA_PENDING_ENSURE,
    DATA_UNLOADING,
    DOMAIN,
    MANAGER_NAME,
    PLATFORMS,
    STATIC_URL,
    WWW_DIR,
)
from .factory import (
    AutoStartStopManagerFactory,
    register_factory,
    unregister_factory,
)
from .models import entry_config
from .registry import (
    async_attach_managers,
    async_reconcile_entities,
    covered_thermostats,
    entity_owner,
    ensure_all_entities,
    get_manager,
    prepare_entity_ids,
)

_LOGGER = get_vtherm_logger(__name__)

#: The integration is configured exclusively through config entries: it takes no
#: ``configuration.yaml`` section. Declaring the empty schema is what hassfest
#: expects from an integration defining ``async_setup``.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def _manifest_version() -> str:
    """Read the integration version from the shipped manifest."""
    manifest = Path(__file__).parent / "manifest.json"
    try:
        return str(json.loads(manifest.read_text(encoding="utf-8"))["version"])
    except (OSError, KeyError, ValueError):
        return "0"


#: Version used to bust the browser cache of the UI module.
_VERSION = _manifest_version()


def _entries(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Return the plugin entries registry (``entry_id`` -> values)."""
    return hass.data.setdefault(DOMAIN, {}).setdefault(DATA_ENTRIES, {})


@callback
def _has_active_entries(hass: HomeAssistant) -> bool:
    """Return whether at least one loaded entry is not unloading."""
    data = hass.data.get(DOMAIN)
    if not data:
        return False
    loaded = data.get(DATA_ENTRIES, {})
    unloading = data.get(DATA_UNLOADING, set())
    return any(entry_id not in unloading for entry_id in loaded)


@callback
def _schedule_ensure_all_entities(hass: HomeAssistant) -> None:
    """Defer and coalesce post-removal entity creation past event dispatch."""
    if not _has_active_entries(hass):
        return
    data = hass.data[DOMAIN]
    if data.get(DATA_PENDING_ENSURE) is not None:
        return
    data[DATA_PENDING_ENSURE] = hass.loop.call_soon(_run_deferred_ensure, hass)


@callback
def _cancel_pending_ensure_if_idle(hass: HomeAssistant) -> None:
    """Cancel any pending deferred ensure callback when no active entry remains."""
    if _has_active_entries(hass):
        return
    data = hass.data.get(DOMAIN)
    if not data:
        return
    handle: asyncio.Handle | None = data.pop(DATA_PENDING_ENSURE, None)
    if handle is not None:
        handle.cancel()


@callback
def _run_deferred_ensure(hass: HomeAssistant) -> None:
    """Execute deferred post-removal entity creation safely."""
    data = hass.data.get(DOMAIN)
    if not data:
        return
    data.pop(DATA_PENDING_ENSURE, None)
    if not _has_active_entries(hass):
        return
    try:
        ensure_all_entities(hass)
    except ConfigEntryError as err:
        _LOGGER.error(
            "Could not create auto start/stop entities after registry removal: %s",
            err,
        )


async def _reresolve_managers(hass: HomeAssistant) -> None:
    """Re-resolve every manager after a coverage or seed change.

    A change to an entry no longer reloads any thermostat: the entry grants
    coverage and seeds, so re-running the managers' ``post_init`` and recreating
    the missing controls is enough. The existing managers keep their live state;
    a thermostat that gained or lost coverage gains or loses its controls here.

    Creating a covering entry while Home Assistant runs does not rebuild the
    thermostats, so a thermostat covered for the first time has no plugin
    manager yet. Attaching the missing managers here makes its controls available
    immediately, without waiting for a restart and without reloading anything.
    """
    await async_reconcile_entities(hass)
    await async_attach_managers(hass)
    for unique_id in covered_thermostats(hass):
        manager = get_manager(hass, unique_id)
        if manager is not None:
            manager.post_init({})


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Register the factory as soon as the integration is loaded."""
    del config
    register_factory(hass, AutoStartStopManagerFactory(hass))
    if DASHBOARD_DOMAIN in hass.config.components:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(WWW_DIR), cache_headers=False)]
        )
        _register_ui_plugin(hass)
    return True


@callback
def _register_ui_plugin(hass: HomeAssistant) -> None:
    """Declare the UI module to the dashboard, keyed by version.

    The dashboard is only known at runtime, so the module is served from the
    plugin's own static path and its URL carries the version. A reload gives the
    new one. Nothing is declared when the dashboard is absent, so a missing
    dashboard leaves no trace in a registry nothing reads.
    """
    api = VThermAPI.get_vtherm_api(hass)
    if api is None:
        return
    api.register_ui_plugin(
        DOMAIN,
        f"{STATIC_URL}/vtherm-auto-start-stop.js?v={_VERSION}",
        DASHBOARD_VERSION,
        load_after=[MANAGER_NAME],
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one global or dedicated entry."""
    _entries(hass)[entry.entry_id] = entry_config(entry)
    complete = False
    try:
        await async_reconcile_entities(hass)
        for unique_id in covered_thermostats(hass):
            owner = entity_owner(hass, unique_id)
            if owner is not None:
                prepare_entity_ids(hass, owner, unique_id)

        @callback
        def registry_changed(event: Event) -> None:
            if event.data["action"] == "remove":
                _schedule_ensure_all_entities(hass)
            elif event.data["entity_id"].startswith("climate."):
                hass.async_create_task(async_reconcile_entities(hass))

        entry.async_on_unload(
            hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, registry_changed)
        )
        entry.async_on_unload(lambda: _cancel_pending_ensure_if_idle(hass))
        register_factory(hass, AutoStartStopManagerFactory(hass))
        entry.async_on_unload(entry.add_update_listener(_async_update_options))
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        if hass.state == CoreState.running:
            await _reresolve_managers(hass)
        complete = True
    finally:
        if not complete:
            _entries(hass).pop(entry.entry_id, None)
            _cancel_pending_ensure_if_idle(hass)
            await async_reconcile_entities(hass)
    return True


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply changed options without reloading any thermostat.

    The entry only grants coverage and seeds controls that have no restored
    state, so a change is absorbed by a re-resolution of the managers rather than
    a reload of the Versatile Thermostat entries.
    """
    _entries(hass)[entry.entry_id] = entry_config(entry)
    if hass.state == CoreState.running:
        await _reresolve_managers(hass)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload an entry, removing the factory once no entry remains."""
    unloading = hass.data.setdefault(DOMAIN, {}).setdefault(DATA_UNLOADING, set())
    unloading.add(entry.entry_id)
    _cancel_pending_ensure_if_idle(hass)
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        unloading.discard(entry.entry_id)
        return False
    await async_reconcile_entities(hass, remove_registry=False)
    _entries(hass).pop(entry.entry_id, None)
    unloading.discard(entry.entry_id)
    if not _entries(hass):
        unregister_factory(hass)
    await async_reconcile_entities(hass)
    if not _entries(hass):
        _cancel_pending_ensure_if_idle(hass)
        hass.data.pop(DOMAIN, None)
    return True
