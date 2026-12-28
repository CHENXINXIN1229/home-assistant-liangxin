"""The Liangxin Home Assistant integration."""

from functools import partial

from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import LiangxinClient
from .const import CONF_PASSWORD, CONF_PHONE, DOMAIN, PROFILE_FILE
from .coordinator import LiangxinCoordinator
from .profile import ProfileError, load_profile

PLATFORMS = [
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.COVER,
    Platform.FAN,
    Platform.SELECT,
]


async def async_load_profile(hass):
    """Load the bundled profile or an existing override off the event loop."""
    return await hass.async_add_executor_job(
        partial(load_profile, hass.config.path(PROFILE_FILE), optional=True)
    )


async def async_create_client(hass, phone, password):
    profile = await async_load_profile(hass)
    return LiangxinClient(
        async_get_clientsession(hass), phone, password, profile=profile
    )


def stage_client(hass, phone, client):
    # Reuse the freshly verified session once. Unclaimed clients expire quickly.
    clients = hass.data.setdefault(DOMAIN, {})
    clients[phone] = client

    def discard():
        if clients.get(phone) is client:
            clients.pop(phone, None)

    hass.loop.call_later(60, discard)


async def async_setup_entry(hass, entry):
    phone = entry.data[CONF_PHONE]
    client = hass.data.get(DOMAIN, {}).pop(phone, None)
    if client is None:
        try:
            client = await async_create_client(hass, phone, entry.data[CONF_PASSWORD])
        except ProfileError as exc:
            raise ConfigEntryNotReady(str(exc)) from exc
    coordinator = LiangxinCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
