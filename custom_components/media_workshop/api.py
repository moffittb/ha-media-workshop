"""Isolated enrollment and aggregate v1 observation over verified TLS."""
import asyncio
import hashlib
import ipaddress
import json
import math
import re
import ssl

import aiohttp

DOMAIN = "media_workshop"
OUTCOMES = ("succeeded", "skipped", "failed", "cancelled", "interrupted")
ENUMS = {
    "ownership": ("locked", "stopped", "blocked", "unknown"),
    "storage": ("ok", "low", "unavailable"),
    "dependencies": ("ok", "advisory", "missing", "unknown"),
    "last_outcome": OUTCOMES,
    "active_phase": ("extracting", "preparing", "downloading", "transfer_finished",
                     "post_processing", "verifying"),
}
TRANSFER = ("percent", "speed_bps", "eta_seconds")
FIELDS = {"version", "recent", "pending", "paused", "free_gib", *ENUMS, *TRANSFER}


class Failure(Exception):
    """Only fixed error keys cross into HA."""


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def parse(raw):
    try:
        data = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
        if not isinstance(data, dict) or type(data.get("version")) is not int:
            raise ValueError
        if data["version"] != 1:
            raise Failure("incompatible")
        if data.keys() != FIELDS or type(data["paused"]) is not bool:
            raise ValueError
        for key, choices in ENUMS.items():
            if key in ("active_phase", "last_outcome") and data[key] is None:
                continue
            if data[key] not in choices:
                raise ValueError
        counts = data["recent"]
        if not isinstance(counts, dict) or counts.keys() != set(OUTCOMES):
            raise ValueError
        free = data["free_gib"]
        if (free is None) != (data["storage"] == "unavailable"):
            raise ValueError
        integers = [data["pending"], *counts.values()]
        if free is not None:
            integers.append(free)
        if any(type(n) is not int or not 0 <= n < 2**63 for n in integers):
            raise ValueError
        total = sum(counts.values())
        last = data["last_outcome"]
        if total > 5 or (total == 0) != (last is None) or (last and not counts[last]):
            raise ValueError
        for key in TRANSFER:
            n = data[key]
            if n is None:
                continue
            if (data["active_phase"] != "downloading" or data["ownership"] != "locked"
                    or type(n) not in (int, float) or not math.isfinite(n)
                    or n < 0 or (key == "percent" and n > 100)):
                raise ValueError
        return data
    except (ValueError, RecursionError, OverflowError):
        raise Failure("invalid_response") from None


class Observer:
    """Construct on an executor. Trust only the issuer transferred by the owner."""

    def __init__(self, port, token, certificate, identity, address="127.0.0.1"):
        if type(port) is not int or not 1024 <= port <= 65535 or port == 8765:
            raise Failure("invalid_port")
        if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            raise Failure("invalid_auth")
        try:
            if not isinstance(address, str):
                raise ValueError
            # Legacy guided entries used the dashboard host. Only try
            # the dedicated loopback IP, still requiring the original issuer.
            if address == "127.0.0.1":
                address = "127.0.0.2"
            ip = ipaddress.IPv4Address(address)
            if address != "127.0.0.2" and not any(
                ip in ipaddress.IPv4Network(net)
                for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
            ):
                raise ValueError
        except ValueError:
            raise Failure("invalid_setup") from None
        self._url = f"https://{ip}:{port}/api/v1/"
        self._token = token
        self._tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self._tls.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            if not isinstance(certificate, str) or len(certificate) > 8192 or not re.fullmatch(
                r"-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----",
                certificate.strip()
            ):
                raise ValueError
            self._tls.load_verify_locations(cadata=certificate.strip())
            issuers = self._tls.get_ca_certs(binary_form=True)
            if len(issuers) != 1:
                raise ValueError
        except (ValueError, ssl.SSLError):
            raise Failure("invalid_certificate") from None

        self.identity = hashlib.sha256(issuers[0]).hexdigest()
        if identity != self.identity:
            raise Failure("wrong_identity")

    async def read(self):
        return parse(await self._request(False))

    async def enroll(self):
        raw = await self._request(True)
        try:
            result = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
            if (not isinstance(result, dict)
                    or result.keys() != {"scope", "identity", "client", "code", "token"}
                    or result["identity"] != self.identity or result["scope"] != "aggregate"
                    or not re.fullmatch("[0-9a-f]{32}", result["client"])
                    or not re.fullmatch("[0-9a-f]{12}", result["code"])
                    or not re.fullmatch("[A-Za-z0-9_-]{43}", result["token"])):
                raise ValueError
            return result
        except (ValueError, TypeError, RecursionError):
            raise Failure("invalid_response") from None

    async def _request(self, pairing, signed=None):
        headers = {"Authorization": f"Bearer {self._token}", "Accept-Encoding": "identity"}
        if signed:
            headers["X-Workshop-Request"] = signed
        if pairing:
            headers.update({"X-Workshop-Identity": self.identity, "X-Workshop-Scope": "aggregate"})
        try:
            async with asyncio.timeout(5), aiohttp.ClientSession(
                cookie_jar=aiohttp.DummyCookieJar(), trust_env=False, auto_decompress=False
            ) as session:
                async with session.request(
                    "POST" if pairing or signed else "GET",
                    self._url + ("operations" if signed else "pairing" if pairing else "observation"), ssl=self._tls, allow_redirects=False,
                    headers=headers
                ) as response:
                    if response.status == 401:
                        raise Failure("invalid_auth")
                    if response.status != 200:
                        raise Failure("cannot_connect")
                    if response.content_type != "application/json" or "Content-Encoding" in response.headers:
                        raise Failure("invalid_response")
                    raw = bytearray()
                    async for chunk in response.content.iter_chunked(4096):
                        raw.extend(chunk)
                        if len(raw) > (8192 if signed else 4096):
                            raise Failure("invalid_response")
                    return raw
        except (aiohttp.ClientSSLError, ssl.SSLError):
            raise Failure("invalid_certificate") from None
        except (aiohttp.ClientError, TimeoutError, OSError):
            raise Failure("cannot_connect") from None
