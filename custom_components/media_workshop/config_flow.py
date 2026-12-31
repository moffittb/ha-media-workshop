"""Explicit trust transfer and owner approval for aggregate observation."""
import json
import re
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from homeassistant.core import callback
from .actions import exchange
import time

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import DOMAIN, Failure, Observer, unique

SETUP = vol.Schema({vol.Required("invitation"): TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="off"))})


def invitation(text):
    try:
        if not isinstance(text, str) or len(text) > 12000:
            raise ValueError
        data = json.loads(text, object_pairs_hook=unique)
        if not isinstance(data, dict) or data.keys() - {"address"} != {"certificate", "ticket", "identity", "port"}:
            raise ValueError
        data.setdefault("address", "127.0.0.1")
        return data
    except (ValueError, RecursionError):
        raise Failure("invalid_setup") from None


class WorkshopFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return AccessFlow()

    async def async_step_user(self, user_input=None):
        return await self._configure(user_input, None)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._configure(user_input, self._get_reauth_entry())

    async def async_step_reconfigure(self, user_input=None):
        return await self._configure(user_input, self._get_reconfigure_entry(), rotate=True)

    async def _client(self, data, token):
        return await self.hass.async_add_executor_job(
            Observer, data["port"], token, data["certificate"], data["identity"], data["address"]
        )

    async def _configure(self, values, entry, rotate=False):
        errors = {}
        if values is not None:
            try:
                data = invitation(values["invitation"])
                ticket = data.pop("ticket")
                client = await self._client(data, ticket)
                if entry:
                    if entry.unique_id != client.identity:
                        raise Failure("wrong_identity")
                else:
                    await self.async_set_unique_id(client.identity)
                    self._abort_if_unique_id_configured()
                grant = await client.enroll()
            except Failure as err:
                errors["base"] = str(err)
            else:
                if rotate and grant["client"] != entry.data["client"]:
                    return self.async_abort(reason="wrong_client")
                self._entry = entry
                self._rotate = rotate
                self._deadline = time.monotonic() + 300
                self._pending = dict(data, client=grant["client"], token=grant["token"])
                self._code = grant["code"]
                return await self.async_step_approve()
        return self.async_show_form(
            step_id="reconfigure" if rotate else "reauth_confirm" if entry else "user",
            data_schema=SETUP, errors=errors
        )

    async def async_step_approve(self, user_input=None):
        data = self._pending
        if time.monotonic() >= self._deadline:
            return self.async_abort(reason="expired")
        errors = {}
        if user_input is not None:
            try:
                observer = await self._client(data, data["token"])
                await observer.read()
            except Failure as err:
                errors["base"] = "pending" if str(err) == "invalid_auth" else str(err)
            else:
                if self._entry:
                    return self.async_update_reload_and_abort(
                        self._entry, data=data,
                        reason="reconfigure_successful" if self._rotate else "reauth_successful"
                    )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Media Workshop", data=data)
        return self.async_show_form(
            step_id="approve", data_schema=vol.Schema({}), errors=errors,
            description_placeholders=dict(identity=data["identity"], client=data["client"],
                                          code=self._code)
        )


class AccessFlow(config_entries.OptionsFlow):
    """Exchange public verification keys only through the trusted owner UIs."""

    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        if not hasattr(self, "_key"):
            self._key = Ed25519PrivateKey.generate()
            self._binding = entry.data["token"]
        if self._binding != entry.data["token"] or entry.state.value != "loaded":
            return self.async_abort(reason="changed")
        proof = ":".join((entry.unique_id, entry.data["client"],
                          self._key.public_key().public_bytes_raw().hex()))
        errors = {}
        if user_input is not None:
            pin = user_input["response_key"]
            if re.fullmatch("[a-f0-9]{64}", pin):
                data = dict(entry.data, operations=dict(
                    private=self._key.private_bytes_raw().hex(), response_key=pin))
                try:
                    await exchange(entry.runtime_data.client, data, "access", {}, str(uuid4()))
                except Failure:
                    pass
                else:
                    if self._binding != entry.data["token"]:
                        return self.async_abort(reason="changed")
                    self.hass.config_entries.async_update_entry(entry, data=data)
                    return self.async_create_entry(title="", data={})
            errors["base"] = "verification"
        return self.async_show_form(step_id="init", description_placeholders={"proof":proof},
            data_schema=vol.Schema({vol.Required("response_key"):str}), errors=errors)
