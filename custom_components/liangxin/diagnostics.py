"""Aggregate troubleshooting information from the last poll. No cloud calls."""


async def async_get_config_entry_diagnostics(hass, entry):
    """Include only counts and coordinator health, never user or device data."""
    coordinator = entry.runtime_data
    devices = list((coordinator.data or {}).values())
    return {
        "last_update_success": coordinator.last_update_success,
        "devices": len(devices),
        "online": sum(d.online is True for d in devices),
        "offline": sum(d.online is False for d in devices),
        "unknown_connection": sum(d.online is None for d in devices),
        "without_schema": sum(not d.schema for d in devices),
        "state_read_failed": sum(d.state_read_failed for d in devices),
    }
