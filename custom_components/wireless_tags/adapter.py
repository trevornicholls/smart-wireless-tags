"""Bounded read-only inventory session, with no disk cookie or password store."""
import asyncio
from email.utils import parsedate_to_datetime
from dataclasses import replace
from datetime import datetime, timezone
import json
import math
import re
import ssl
import time
from urllib.parse import urlsplit
from uuid import UUID

import certifi
import httpx2 as http

from datetime import timedelta
from math import isfinite
from . import client as contract
from .groups import GroupPage, discover_groups

ROOT = contract.ORIGIN
APPROVED_HOST = urlsplit(ROOT).hostname
LOGIN = "/ethAccount.asmx/SignInEx"
MANAGERS = "/ethAccount.asmx/GetTagManagers3"
TAGS = "/ethClient.asmx/GetTagList2"
MODE = "/ethClient.asmx/LoadMotionSensorConfig"
MAX_BYTES = 1024 * 1024
UTC = timezone.utc


class VendorError(Exception):
    """No response body, credentials, identifiers or HTTP exception in diagnostics."""


def require(ok):
    if not ok:
        raise VendorError("Invalid inventory or unexpected service route")


def integer(value, low=0, high=255):
    require(type(value) is int and low <= value <= high)
    return value


def flag(value):
    require(type(value) is bool)
    return value


def number(value, low, high):
    require(type(value) in (int, float) and low <= value <= high and isfinite(value))
    return value


def filetime(value, received):
    """Preserve integer ticks until conversion. A zero means no vendor update."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
        value = int(value)
    integer(value, 0, 10**18)
    if not value:
        return None
    at = datetime(1601, 1, 1, tzinfo=UTC) + timedelta(microseconds=value // 10)
    require(2010 <= at.year and at <= received + timedelta(minutes=5))
    return at


def note_metadata(row, trace):
    """Record only the stage of a conflicting hint. Never use it as a route."""
    if trace.op in trace.metadata_conflict:
        return
    for key, value in row.items():
        if key.lower() != "wsroot" or not isinstance(value, str):
            continue
        hint = value.strip()
        if not hint:
            continue
        try:
            # Accept case, default port, paths and scheme-relative formatting.
            url = urlsplit(hint if "://" in hint or hint.startswith("//") else "//" + hint)
            host, port = url.hostname, url.port
            if not host or any(c.isspace() for c in host):
                continue
            if (host.rstrip(".") != APPROVED_HOST
                    or url.scheme not in ("", "https") or port not in (None, 443)):
                trace.metadata_conflict.append(trace.op)
                return
        except ValueError:
            # Uninterpretable metadata has no bearing on the transport.
            continue


def distinct(pairs):
    result = {}
    for key, val in pairs:
        require(key not in result)
        result[key] = val
    return result


def reject_constant(_value):
    raise VendorError("Invalid JSON number")


ORDER = (LOGIN, MANAGERS, TAGS)
LIMIT = 10
def utc():
    return datetime.now(timezone.utc)


def context():
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_verify_locations(cafile=certifi.where())
    return tls


def transport():
    tls = context()
    require(tls.verify_mode == ssl.CERT_REQUIRED and tls.check_hostname and not tls.keylog_filename)
    return http.AsyncHTTPTransport(verify=tls, trust_env=False, retries=0, http2=False)


def finite_float(text):
    value = float(text)
    require(math.isfinite(value))
    return value


async def bounded(response, limit, types):
    h = response.headers
    require(not response.history)
    require(h.get("content-encoding", "identity").lower() == "identity")
    require(h.get("content-type", "").partition(";")[0].strip().lower() in types)
    if "content-length" in h:
        length = h["content-length"]
        require("transfer-encoding" not in h and length.isdecimal() and int(length) <= limit)
    raw = bytearray()
    async for chunk in response.aiter_raw():
        require(len(raw) + len(chunk) <= limit)
        raw.extend(chunk)
    return raw.decode("utf-8")


async def json_object(response, limit):
    raw = await bounded(response, limit, ("application/json",))
    obj = json.loads(raw, object_pairs_hook=distinct,
                     parse_constant=reject_constant, parse_float=finite_float)
    require(type(obj) is dict)
    return obj


def rejection(obj):
    # A diagnostic signal only. Do not scan arbitrary text, stack traces, or
    # user-controlled fields. Neither a 500 alone nor an absent cookie proves rejection.
    if obj.keys() <= {"Message", "ExceptionType", "StackTrace"} and all(
            v is None or type(v) is str for v in obj.values()):
        message = obj.get("Message")
        if type(message) is str and message.strip().lower() in (
                "unauthorized", "authentication failed", "authentication failed."):
            return "service_auth"
    if set(obj) == {"d"} and type(obj["d"]) is dict and obj["d"].get("success") is False:
        return "service_negative"
    return None


def retry_delay(headers):
    """A 429 applies to the whole account. Accept seconds or an HTTP date."""
    value = headers.get("retry-after", "").strip()
    try:
        if value.isascii() and value.isdecimal():
            return min(int(value), 86400)
        when = parsedate_to_datetime(value)
        return min(86400, max(0, math.ceil((when - utc()).total_seconds())))
    except (ValueError, TypeError, OverflowError, IndexError):
        return 0


async def server_error(response):
    # Already refused. Inspect only this response, and never recover a session.
    try:
        async with asyncio.timeout(0.75):
            hint = rejection(await json_object(response, 8192))
    except Exception:
        hint = None
    return "service_auth" if hint == "service_auth" else "server_error"


async def read_body(response, trace):
    require(response.status_code == 200)
    obj = await json_object(response, MAX_BYTES)
    if (hint := rejection(obj)):
        trace.rule = hint
        raise VendorError
    require(set(obj) == {"d"})
    return obj["d"]


def tick():
    return time.monotonic()


class Session:
    """One sign-in and manager list, then bounded reads on the same client."""

    def __init__(self, username, backend, trace, guard):
        self.trace = trace
        self.username = contract.text(username)
        self.guard = guard
        self.backend = backend
        self.used = self.closed = False
        self.count = 0
        self.client = None
        self.scope = None
        self.owner = None
        self.modes = {}
        self.recheck = set()
        self.mode_retry_used = set()
        self.cooldown = 0.0
        self.switched = False
        self.revoked = set()
        self.denied_hubs = {}

    def check_limit(self, trace, response=None):
        if response is not None:
            self.cooldown = max(self.cooldown, tick() + max(120, retry_delay(response.headers)))
        remaining = self.cooldown - tick()
        if remaining > 0:
            trace.rule = "status_429"
            trace.status = 429
            trace.retry_after = math.ceil(remaining)
            raise VendorError


    async def _post(self, client, path, body, *, manager=None):
        self.trace.op = {LOGIN:"login", MANAGERS:"managers", TAGS:"tags", MODE:"mode"}[path]
        self.trace.rule = "attempt"
        self.trace.status = self.trace.retry_after = None
        self.check_limit(self.trace)
        require(self.used and not self.closed and (path == ORDER[self.count] if self.count < 2 else path in (TAGS, MANAGERS, MODE)))
        begin, sent = tick(), utc()
        async with asyncio.timeout(LIMIT):
            target = ROOT + path
            self.trace.rule = "request_url"
            if path == MODE:
                require(manager in self.scope[0] and manager.isascii() and manager.isprintable())
                request = client.build_request("POST", target, json=body, headers={"X-Set-Mac":manager})
            else:
                request = client.build_request("POST", target, json=body)
            require(str(request.url) == target and request.url.scheme == "https")
            self.trace.rule = "legacy"
            require(self.guard())
            self.trace.rule = "network"
            self.trace.status = None
            self.count += 1
            self.trace.count = self.count
            response = await client.send(request, stream=True)
            try:
                self.trace.rule = "response_url"
                require(str(response.url) == target and response.url == request.url)
                status = response.status_code
                self.trace.status = status
                if 300 <= status < 400:
                    self.trace.rule = "redirect"
                    raise VendorError
                if status != 200:
                    self.trace.rule = ("login_401" if path == LOGIN and status == 401 else
                                       {403:"status_403",429:"status_429"}.get(status,"status_other"))
                    if status == 401 and path != LOGIN:
                        self.trace.rule = "session_expired"
                    if status == 429:
                        self.check_limit(self.trace, response)
                    if status == 500:
                        self.trace.rule = await server_error(response)
                    raise VendorError
                self.trace.rule = "body_format"
                data = await read_body(response, self.trace)
            finally:
                await response.aclose()
        received, elapsed = utc(), tick() - begin
        wall = (received - sent).total_seconds()
        self.trace.rule = "deadline"
        require(elapsed < LIMIT)
        self.trace.rule = "elapsed"
        require(wall >= 0 and abs(wall - elapsed) < 1)
        self.trace.rule = "deadline"
        return data, received

    def check_hint(self, row):
        note_metadata(row, self.trace)
        if self.trace.metadata_conflict:
            self.trace.rule = "metadata_conflict"
            raise VendorError

    async def run(self, password, expected=None):
        require(not self.used and not self.closed)
        self.used = True
        try:
            self.client = http.AsyncClient(
                transport=self.backend, trust_env=False, follow_redirects=False,
                timeout=LIMIT, headers={"Accept-Encoding":"identity","Accept":"application/json",
                    "Content-Type":"application/json; charset=utf-8","Connection":"close"})
            async with asyncio.timeout(40):
                info, at = await self._post(self.client, LOGIN,
                    {"email": self.username, "password": password})
                del password
                self.trace.rule = "server_clock"
                stamp = filetime(info.get("serverTime"), at) if type(info) is dict else None
                require(stamp and abs((at - stamp).total_seconds()) <= 300)
                self.check_hint(info)
                self.trace.rule = "account"
                email = contract.text(info.get("loginEmail"))
                require(self.username == email or self.username == info.get("username"))
                principal = info.get("accountId")
                if principal is not None:
                    contract.text(principal)
                contract.scope(info, email, principal)
                self.owner = contract.key("account", principal) if principal else contract.key("email", email)
                if expected is not None and self.owner != expected:
                    self.trace.rule = "wrong_account"
                    raise VendorError
                flags = [flag(info[k]) for k in ("limited", "isLimited") if k in info]
                self.limited = flags[0] if len(set(flags)) == 1 else None
                self.conflicting = len(set(flags)) > 1
                self.trace.rule = "database"
                self.first_db = contract.positive(info["dbid"]) if "dbid" in info else None
                del info
                self.scope = ({}, email, principal)
                return self.owner, await self.discover(managers=True)
        except BaseException:
            await self.close()
            raise
        finally:
            self.username = None

    async def managers(self, email, principal):
        limited, first_db = self.limited, self.first_db
        data, _ = await self._post(self.client, MANAGERS, {})
        self.trace.rule = "manager_list"
        require(type(data) is dict and type(data.get("managers")) is list)
        self.check_hint(data)
        allowed, denied = [], {}
        seen = set()
        for manager in data["managers"]:
            self.trace.rule = "manager_list"
            require(type(manager) is dict)
            self.trace.rule = "database"
            require(manager.get("linkedToMac") in (None, ""))
            self.check_hint(manager)
            contract.positive(manager.get("dbid"))
            mac = contract.text(manager.get("mac"))
            require(mac.casefold() not in seen)
            seen.add(mac.casefold())
            if self.switched and manager.get("canRead") is False:
                contract.scope(manager, email, principal)
                denied[mac] = manager["dbid"]
            else:
                allowed.append(manager)
        self.trace.rule = "manager_list"
        hubs, selected = contract.decode_managers(dict(data, managers=allowed), limited, principal, email)
        self.trace.rule = "database"
        require(not selected or selected[0][0] == ROOT)
        if first_db is not None:
            require(selected == [(ROOT, first_db)] or
                    (not selected and first_db in denied.values()))
        self.denied_hubs = denied
        if self.conflicting:
            hubs = {k: replace(v, access="Unknown") for k, v in hubs.items()}
        return hubs

    async def discover(self, managers=False):
        require(self.scope and not self.closed)
        hubs, email, principal = self.scope
        self.trace.metadata_conflict.clear()
        self.revoked.clear()
        if managers or not hubs:
            hubs = await self.managers(email, principal)
            self.scope = (hubs, email, principal)
        rows = []
        if hubs:
            rows, _ = await self._post(self.client, TAGS, {})
        self.trace.rule = "tag_list"
        if self.switched:
            result = await inventory(rows, hubs, email, principal, self.trace, denied_hubs=self.denied_hubs)
        else:
            result = await inventory(rows, hubs, email, principal, self.trace)
        if self.revoked:
            result = replace(result, tags={k:t for k,t in result.tags.items() if k not in self.revoked})
        await self.configure_roles(result, managers)
        return result

    async def configure_roles(self, result, rediscover):
        # Only fully validated, unambiguous identities from this scan are eligible.
        pending = {}
        for tag in result.tags.values():
            if "monitoring_mode" in tag.values and tag.binding[4] in (12, 13, 21, 26):
                pending[tag.binding] = tag
        self.modes = {key: mode for key, mode in self.modes.items() if key in pending}
        self.recheck.intersection_update(pending)
        self.mode_retry_used.intersection_update(pending)
        if rediscover:
            self.recheck.update(pending)
        deadline = tick() + 8
        reads = 0
        # New bindings and ordinary checks take priority over optional retries.
        for key in sorted(pending, key=lambda item: (item in self.modes, item in self.mode_retry_used)):
            tag = pending[key]
            if tag.uid in self.revoked:
                continue
            mac, db, slot, uid, _, _ = key
            code = tag.values["event_code"]
            known = self.modes.get(key)
            conflict = (known is True and code in (2,5,6)) or (known is False and code in (3,4))
            if conflict:
                self.recheck.add(key)
            if (key not in self.modes or key in self.recheck) and reads < 16 and tick() < deadline:
                reads += 1
                self.recheck.discard(key)
                transient = False
                try:
                    async with asyncio.timeout(deadline - tick()):
                        payload, _ = await self._post(self.client, MODE, {"id": str(slot)}, manager=mac)
                    if type(payload) is dict:
                        contract.scope(payload, self.scope[1], self.scope[2])
                        self.check_hint(payload)
                        require(payload.get("mac", mac) == mac
                                and contract.positive(payload.get("dbid", db)) == db
                                and contract.local_slot(payload.get("slaveId", slot)) == slot
                                and contract.text(payload.get("uuid", uid)).lower() == uid)
                    self.modes[key] = motion_setting({"d":payload})
                    del payload
                    if self.modes[key] is not None:
                        self.mode_retry_used.discard(key)
                except (TimeoutError, http.TransportError, OSError):
                    # Optional reads never cause a second login or lose the snapshot.
                    self.modes[key] = None
                    transient = self.trace.rule in ("network", "body_format") and self.trace.status in (None, 200)
                    deadline = 0
                except VendorError:
                    if self.trace.status not in (403, 404, 500, 502, 503, 504) or self.trace.rule in (
                            "redirect", "response_url", "service_auth", "metadata_conflict"):
                        raise
                    self.modes[key] = None
                    if self.trace.status >= 500:
                        transient = True
                        deadline = 0
                # Reuse the next inventory and its shared budget. Only a verified
                # mode or a new binding restores the extra attempt after failure.
                if transient and key not in self.mode_retry_used:
                    self.mode_retry_used.add(key)
                    self.recheck.add(key)
            door = self.modes.get(key)
            if type(door) is bool:
                role = "Opening" if door else "Motion"
                tag.values["monitoring_mode"] = role
                tag.values.pop("opening", None)
                tag.values.pop("motion", None)
                tag.values.update(contract.event_values(code, role))

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.modes.clear()
        self.recheck.clear()
        self.mode_retry_used.clear()
        self.scope = self.backend = self.username = None
        client, self.client = self.client, None
        if client:
            client.cookies.clear()
            await client.aclose()


def motion_setting(response):
    """Retain only the role flag from a separately obtained settings envelope."""
    payload = response.get("d") if type(response) is dict else None
    door = payload.get("door_mode") if type(payload) is dict else None
    return door if type(door) is bool else None


def channel_facts(row, door=None):
    # These are the qualified quantities only, never a freshness assertion.
    kind = row.get("tagType")
    revision = row.get("rev")
    channels = {}
    if type(kind) is int and type(revision) is int and 0 < revision <= 255:
        if kind in (13, 21, 26, 52, 72):
            channels["temperature"] = "°C"
            # External probe selection can change the interpretation.
            no_rh = revision >= 0x4D and revision & 15 == 0xD
            if (not no_rh and row.get("ds18", False) is False
                    and row.get("shorted", False) is False):
                channels["humidity"] = "%"
        if kind == 26:
            channels["illuminance"] = "lx"
        # A fixed sensor role or a separately scoped configuration can
        # identify a channel even when the snapshot contains no position.
        if kind in (52, 53):
            channels["role"] = "opening"
        elif kind == 72:
            channels["role"] = "motion"
        elif kind in (12, 13, 21, 26) and not (revision >= 0x4E and revision & 15 == 0xE):
            channels["role"] = ("opening" if door else "motion") if type(door) is bool else None
    return {"capabilities": channels}


async def inventory(rows, hubs, email, principal, trace, *, configs=None, denied_hubs=None):
    """Optional current-scan settings scoped to this authenticated session.

    The network reader supplies none. Never accept settings from a tag row.
    """
    require(type(rows) is list and len(rows) <= 250)
    by_mac, evidence = {}, {}
    denied, claims, blocked_slots = set(), {}, set()
    allowed = {mac for mac, m in hubs.items() if m.route[0] == ROOT}
    for row in rows:
        require(type(row) is dict and "mac" in row and "dbid" in row)
        mac = contract.text(row["mac"])
        trace.rule = "database"
        if denied_hubs is not None and mac in denied_hubs:
            require(contract.positive(row["dbid"]) == denied_hubs[mac])
        else:
            require(mac in allowed and contract.positive(row["dbid"]) == hubs[mac].route[1])
        trace.rule = "tag_list"
        uid = contract.text(row.get("uuid")).lower()
        # Deny raw claims of capabilities, model, position, firmware and clocks.
        identity = (mac, uid)
        slot = row.get("slaveId")
        door = None
        if configs and type(slot) is int:
            door = configs.get((mac, hubs[mac].route[1], slot, uid))
        evidence[identity] = channel_facts(row, door)
        keep = {"mac","uuid","slaveId","dbid","name","rev","alive","OutOfRange",
                "batteryRemaining","batteryVolt","postBackInterval","signaldBm","txpwr",
                "temperature","cap","lux","LBTh","eventState","lastComm","v2flag","version1","tagType"}
        contract.scope(row, email, principal)
        note_metadata(row, trace)
        if trace.metadata_conflict:
            trace.rule = "metadata_conflict"
            raise VendorError
        claims[uid] = claims.get(uid, 0) + 1
        if denied_hubs is not None and (mac in denied_hubs or row.get("canRead") is False):
            parsed = UUID(uid)
            require(parsed.int and str(parsed) == uid)
            denied.add(uid)
            if type(slot) is int:
                blocked_slots.add((mac, slot))
            continue
        require(row.get("canRead", True) is True)
        safe = {k:row[k] for k in row.keys() & keep}
        # A malformed or future marker must not poison the persisted ordering guard.
        try:
            now = utc()
            when = filetime(safe.get("lastComm"), now)
            if not when or when > now:
                safe.pop("lastComm", None)
        except (VendorError, ValueError, OverflowError):
            safe.pop("lastComm", None)
        by_mac.setdefault(mac, []).append(safe)

    async def scoped(route):
        # Local partition of one flat response. Never make a fourth request.
        if route[0] != ROOT:
            raise contract.Unavailable
        groups = [{"mac":mac, "tags":tags} for mac,tags in by_mac.items()
                  if hubs[mac].route == route]
        return GroupPage(route, {"d":groups}, evidence)

    result = await discover_groups(scoped, hubs, email, principal)
    if denied or denied_hubs:
        # Never let a second claim turn a denied row into a readable identity.
        rejected = {contract.key("tag", uid) for uid in denied}
        result = replace(result, tags={k:t for k,t in result.tags.items() if k not in rejected
                                      and (t.binding[0],t.binding[2]) not in blocked_slots},
                         denied=frozenset(contract.key("tag", uid) for uid in denied if claims[uid]==1),
                         denied_managers=len(denied_hubs), coverage="Partial",
                         issues=result.issues + len(denied) + len(denied_hubs))
    return result
