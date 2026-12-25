"""Login, password renewal and polling options."""

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import async_create_client, async_load_profile, stage_client
from .api import (
    LiangxinAuthError,
    LiangxinConnectionError,
    LiangxinVerificationRequired,
)
from .const import (
    CONF_INTERVAL,
    CONF_PASSWORD,
    CONF_PHONE,
    DOMAIN,
    UPDATE_INTERVAL_SECONDS,
)
from .profile import ProfileError


def credentials(reauth):
    fields = {}
    if not reauth:
        fields[vol.Required(CONF_PHONE)] = str
    fields[vol.Required(CONF_PASSWORD)] = selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    )
    return vol.Schema(fields)


class LiangxinConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return LiangxinOptionsFlow()

    async def async_step_user(self, user_input=None):
        if user_input is None:
            return await self.async_step_profile()
        return await self._credentials(user_input, None)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_profile()

    async def async_step_profile(self, user_input=None):
        """Ask for credentials only once the local application profile is usable."""
        try:
            await async_load_profile(self.hass)
        except ProfileError:
            return self.async_show_form(
                step_id="profile",
                data_schema=vol.Schema({}),
                errors={"base": "invalid_profile"} if user_input is not None else {},
                description_placeholders={
                    "setup_url": "https://github.com/CHENXINXIN1229/home-assistant-liangxin"
                },
                last_step=False,
            )
        if self.source == config_entries.SOURCE_REAUTH:
            return await self.async_step_reauth_confirm()
        return await self._credentials(None, None)

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._credentials(user_input, self._get_reauth_entry())

    async def _credentials(self, user_input, entry):
        errors = {}
        if user_input is not None:
            phone = (
                entry.data[CONF_PHONE]
                if entry
                else user_input[CONF_PHONE].strip().removeprefix("+86").strip()
            )
            password = user_input[CONF_PASSWORD]
            if not entry and not re.fullmatch(r"1[0-9]{10}", phone):
                errors[CONF_PHONE] = "invalid_phone"
            elif not password:
                errors["base"] = "invalid_auth"
            else:
                if not entry:
                    await self.async_set_unique_id(phone)
                    self._abort_if_unique_id_configured()
                try:
                    client = await async_create_client(self.hass, phone, password)
                    await client.login()
                except ProfileError:
                    errors["base"] = "invalid_profile"
                except LiangxinVerificationRequired:
                    errors["base"] = "verification_required"
                except LiangxinAuthError:
                    errors["base"] = "invalid_auth"
                except LiangxinConnectionError:
                    errors["base"] = "cannot_connect"
                else:
                    title = f"良信互联 · {phone[-4:]}"
                    stage_client(self.hass, phone, client)
                    if entry:
                        return self.async_update_reload_and_abort(
                            entry, title=title, data_updates={CONF_PASSWORD: password}
                        )
                    return self.async_create_entry(
                        title=title, data={CONF_PHONE: phone, CONF_PASSWORD: password}
                    )
        return self.async_show_form(
            step_id="reauth_confirm" if entry else "user",
            data_schema=credentials(bool(entry)),
            errors=errors,
        )


class LiangxinOptionsFlow(config_entries.OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                title="", data={CONF_INTERVAL: int(user_input[CONF_INTERVAL])}
            )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_INTERVAL, UPDATE_INTERVAL_SECONDS
                        ),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=30,
                            max=600,
                            step=1,
                            mode=selector.NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    )
                }
            ),
        )
