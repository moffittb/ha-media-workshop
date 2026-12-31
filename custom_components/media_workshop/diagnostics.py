"""Explicit allowlist. Never include the entry, endpoint, response or exception."""
async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = getattr(entry, "runtime_data", None)
    return {
        "expected_version": 1,
        "connected": bool(coordinator and coordinator.last_update_success),
        "problem": coordinator.problem if coordinator else "not_loaded",
    }
