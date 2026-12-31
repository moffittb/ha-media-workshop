"""HA admin actions. Never forward arbitrary action names or service data."""
import hashlib
import json
import time
from uuid import UUID, uuid4

import jwt
import voluptuous as vol
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.service import async_register_admin_service

from .api import DOMAIN, Failure, unique


def identifier(value):
    try:
        if isinstance(value, str) and str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise vol.Invalid("Use a canonical UUID")


def number(value):
    if type(value) is not int or not 0 <= value < 2**63:
        raise vol.Invalid("Expected a nonnegative integer")
    return value


async def exchange(observer, data, op, fields, request_id):
    try:
        client = data["client"]
        settings = data["operations"]
        audience = observer.identity + ":" + settings["response_key"]
        now = int(time.time())
        request = jwt.encode(dict(iss=client, aud=audience, operation=op, parameters=fields,
            jti=request_id, iat=now, exp=now+30),
            Ed25519PrivateKey.from_private_bytes(bytes.fromhex(settings["private"])),
            headers={"typ":"mw-request+jwt"}, algorithm="EdDSA")
        envelope = json.loads(await observer._request(False, request), object_pairs_hook=unique)
        if not isinstance(envelope, dict) or set(envelope) != {"response"}:
            raise ValueError
        signed = envelope["response"]
        if jwt.get_unverified_header(signed) != {"alg":"EdDSA", "typ":"mw-response+jwt"}:
            raise ValueError
        answer = jwt.decode(signed,
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(settings["response_key"])),
            algorithms=["EdDSA"], issuer=audience, audience=client, options={"strict_aud":True})
        if (answer["jti"] != request_id or answer["exp"]-answer["iat"] != 30
                or answer["request"] != hashlib.sha256(request.encode()).hexdigest()):
            raise ValueError
        if "result" in answer and isinstance(answer["result"], dict):
            return answer["result"]
        if answer.get("error") in ("conflict", "duplicate", "invalid", "denied"):
            raise Failure(answer["error"])
    except (ValueError, TypeError, KeyError, jwt.PyJWTError, RecursionError, OverflowError):
        pass
    raise Failure("unverified")


PAGE = {vol.Optional("offset"):number, vol.Optional("revision"):number}
EXPECTED = {"expected_version":number}
ACTIONS = {
    "access": {}, "queue": PAGE, "profiles": PAGE, "pause": EXPECTED, "resume": EXPECTED,
    "cancel": {**EXPECTED, "job":identifier},
    "move": {**EXPECTED, "job":identifier, "priority":vol.All(int, vol.Range(min=-2,max=2)),
             vol.Optional("position"):vol.All(number,vol.Range(min=1))},
    "select_profile": {"profile":identifier, "version":number, "revision":number,
                       vol.Optional("previous"):identifier},
}


async def handle(call):
    fields = dict(call.data)
    entry = call.hass.config_entries.async_get_entry(fields.pop("entry_id"))
    if (entry is None or entry.domain != DOMAIN or entry.state.value != "loaded"
            or not entry.data.get("operations")):
        raise HomeAssistantError("Configure signed access for this installation first.")
    operation = call.service
    key = fields.pop("request_id", str(uuid4()))
    if operation in ("pause","resume"):
        fields["paused"] = operation == "pause"
        operation = "pause"
    elif operation == "move":
        fields.setdefault("position", None)
    elif operation == "select_profile":
        fields.setdefault("previous", None)
        operation = "select"
    try:
        result = await exchange(entry.runtime_data.client, entry.data, operation, fields, key)
    except Failure as err:
        message = {
            "conflict":"State changed. Refresh before acting.",
            "duplicate":"Request already received. Check current state.",
            "invalid":"Check job, position and revision.",
            "denied":"Permission denied. Review the client in Workshop.",
        }.get(str(err), "No verified result. Check connection, grants and clock. Refresh before retrying.")
        raise HomeAssistantError(message) from None
    if operation in ("pause","move","cancel"):
        await entry.runtime_data.async_request_refresh()
    return result if call.return_response else None


def register(hass):
    for name, fields in ACTIONS.items():
        schema = vol.Schema({"entry_id":str, vol.Optional("request_id"):identifier, **fields},
                            required=True)
        response = SupportsResponse.ONLY if name in ("access","queue","profiles") else SupportsResponse.OPTIONAL
        async_register_admin_service(hass, DOMAIN, name, handle, schema, supports_response=response)
