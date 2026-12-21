"""Read-only discovery contract. Service credentials never follow a response URL."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import math
import re
from uuid import UUID

from .names import display

ORIGIN = "https://my.wirelesstag.net"


class Invalid(Exception):
    """Do not include private input in exceptions."""


class Unavailable(Exception):
    """No qualified session provider or service unavailable."""


def check(ok):
    if not ok:
        raise Invalid


def key(kind, value):
    return kind + "-" + hashlib.sha256(value.encode()).hexdigest()


def text(value):
    check(type(value) is str and 0 < len(value) <= 254 and value.isprintable()
          and value.strip() == value)
    return value


def positive(value):
    check(type(value) is int and 0 < value < 2**31)
    return value


def flag(value):
    check(type(value) is bool)
    return value


def stamp(value):
    if value is None:
        return None
    try:
        result = datetime.fromisoformat(text(value))
        check(result.tzinfo and result <= datetime.now(timezone.utc))
        return result.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        raise Invalid from None


@dataclass(frozen=True, repr=False)
class Manager:
    uid: str
    name: str
    route: tuple
    access: str
    online: bool
    linked: str | None
    coverage: str = "Scope unknown"
    name_fallback: bool = False


@dataclass(frozen=True, repr=False)
class Tag:
    uid: str
    name: str
    manager: str
    online: bool
    model: str
    values: dict
    record_time: int | None = None
    warnings: dict = field(default_factory=dict)
    reachable: bool = False
    binding: tuple | None = None
    name_fallback: bool = False


@dataclass(frozen=True, repr=False)
class Inventory:
    managers: dict
    tags: dict
    complete: bool
    coverage: str = "Scope unknown"
    issues: int = 0
    denied: frozenset = frozenset()
    denied_managers: int = 0


def scope(row, email, account, *, allow_link=False):
    """An adapter must not silently reinterpret alternate routing fields."""
    check(type(row) is dict)
    known = {"mac", "linkedTo", "linkedToMac", "linked", "dbid", "dbids",
             "accountId", "loginEmail", "selected", "uuid", "slaveId", "limited", "isLimited"}
    folded = {k.lower() for k in known}
    for field in row.keys() - known:
        check(type(field) is str)
        name = re.sub("[^a-z0-9]", "", field.lower())
        check(name not in folded and not name.startswith(("linked", "redirect", "database")))
    check(row.get("loginEmail", email) == email and row.get("accountId", account) == account)
    check(row.get("success", True) is True and row.get("error") in (None, ""))
    check(row.get("linkedTo") in (None, "") and row.get("linked", False) is False)
    if not allow_link:
        check(row.get("linkedToMac") in (None, ""))


def decode_managers(data, limited, account, email):
    check(type(data) is dict and type(data.get("managers")) is list)
    scope(data, email, account)
    check(len(data["managers"]) <= 500)
    by_id = {}
    selected = []
    for row in data["managers"]:
        scope(row, email, account, allow_link=True)
        uid = text(row.get("mac"))
        check(uid not in by_id and not any(uid.casefold() == x.casefold() for x in by_id))
        db = positive(row.get("dbid"))
        options = row.get("dbids")
        if options is not None:
            check(type(options) is list and len(options) <= 500)
            choices = {positive(n) for n in options}
            check(db in choices and len(options) == len(choices))
        if flag(row.get("selected", False)):
            selected.append((ORIGIN, db))
        link = row.get("linkedToMac")
        parent = None if link in (None, "") else text(link)
        evidence = [limited] if limited is not None else []
        evidence.extend(flag(row[k]) for k in ("isLimited", "limited") if k in row)
        users = row.get("users", [])
        check(type(users) is list and all(type(u) is dict for u in users))
        matches = [u for u in users if account is not None and u.get("id") == account]
        check(len(matches) <= 1)
        if matches:
            evidence.append(flag(matches[0].get("isLimited")))
        if row.get("canRead", True) is not True:
            raise Invalid
        access = ("Unknown" if len(set(evidence)) != 1 else
                  "Limited" if evidence[0] else "Standard")
        identity = key("manager", uid)
        name, fallback = display(row.get("name"), identity)
        by_id[uid] = Manager(identity, name, (ORIGIN, db), access,
                             flag(row.get("online")), parent, name_fallback=fallback)
    check(len(selected) <= 1)
    for uid, manager in by_id.items():
        if manager.linked:
            other = by_id.get(manager.linked)
            check(other and not other.linked and other.route == manager.route)
    if "dbid" in data:
        check(len(selected) == 1 and positive(data["dbid"]) == selected[0][1])
    return by_id, selected


def numeric(value, low, high):
    return (type(value) in (int, float) and low <= value <= high and math.isfinite(value))


def event_values(code, role):
    """A setting establishes a channel, never a physical state."""
    event = code if type(code) is int and 0 <= code <= 6 else None
    values = {"event_code": event, "armed": event != 0 if event is not None else None}
    if role == "Opening" or (role is None and event in (3, 4)):
        values["opening"] = event == 3 if event in (3, 4) else None
    if role == "Motion" or (role is None and event in (2, 5)):
        values["motion"] = event != 6 if event in (2, 5, 6) else None
    return values


# Product families only. A revision byte qualifies the existing type rules,
# but its flags do not identify a market revision or a firmware release.
_TAG_FAMILIES = {
    26: "Wireless Tag (ALS)",
    52: "Reed KumoSensor",
    53: "Reed KumoSensor",
    72: "PIR KumoSensor",
}


def tag_model(kind, revision):
    """Match only validated numeric families, never provider display strings."""
    if type(kind) is int and type(revision) is int and 0 < revision <= 255:
        return _TAG_FAMILIES.get(kind, "Wireless Tag")
    return "Wireless Tag"


def decode_tag(row, manager, uid):
    """Capability and time evidence comes from the provider, never from a tag name."""
    capabilities = row.get("capabilities", {})
    check(type(capabilities) is dict)
    values = {}
    for source, channel, low, high, factor in (
        ("batteryRemaining", "battery", 0, 2, 100),
        ("batteryVolt", "voltage", 0, 10, 1),
        ("signaldBm", "signal", -200, 0, 1),
        ("postBackInterval", "interval", 1, 86400, 1),
        ("txpwr", "tx", 0, 255, 100 / 255),
    ):
        if numeric(row.get(source), low, high):
            values[channel] = round(row[source] * factor, 3)
    for channel, field, unit, low, high in (
        ("temperature", "temperature", "°C", -273.15, 1000),
        ("humidity", "cap", "%", 0, 100),
        ("illuminance", "lux", "lx", 0, 1e8),
    ):
        if capabilities.get(channel) != unit:
            continue
        reading = row.get(field)
        usable = numeric(reading, low, high)
        values[channel] = None
        values[channel + "_quality"] = ("missing" if reading is None else
                                        "reported" if usable else "invalid")
        values["reported_" + channel] = reading if usable else None

    # Match the library's low-battery comparison on unrounded volts.
    # A disabled or absent threshold cannot establish a healthy battery.
    volts, threshold = row.get("batteryVolt"), row.get("LBTh")
    if numeric(threshold, 0, 10) and threshold > 0:
        values["battery_threshold"] = threshold
        values["low_battery"] = volts <= threshold if numeric(volts, 0, 10) else None

    alive, out = row.get("alive"), row.get("OutOfRange")
    reachable = manager.online is True and alive is True
    online = reachable and out is False
    if type(out) is bool:
        values["presence"] = not out
        values["out_of_range"] = out

    # Decode only recognised event states. Capability alone is not a mode.
    if "role" in capabilities:
        role = capabilities["role"]
        values["monitoring_mode"] = {"opening": "Opening", "motion": "Motion"}.get(role)
        values.update(event_values(row.get("eventState"), values["monitoring_mode"]))

    # A contact marker does not date a measurement or identify a batch size.
    rev, ver, kind, flags = (row.get(k) for k in ("rev","version1","tagType","v2flag"))
    selectable = (all(type(v) is int for v in (rev, ver, kind, flags))
                  and 0 <= flags <= 255 and (ver >= 4 or (rev > 144 and kind != 26)
                                            or rev > 176 or (kind == 32 and rev >= 33)))
    values["buffering"] = ("Enabled" if flags & 8 else "Disabled") if selectable else "Unverified"
    tick = row.get("lastComm")
    if type(tick) is str and re.fullmatch("[0-9]{1,19}", tick):
        tick = int(tick)
    if type(tick) is not int or not 0 < tick < 2**63:
        tick = None
    identity = key("tag", uid)
    name, fallback = display(row.get("name"), identity)
    return Tag(identity, name, manager.uid, online, tag_model(kind, rev), values,
               tick, {}, reachable, name_fallback=fallback)


def local_slot(value):
    check(type(value) is int and 0 <= value < 2**31)
    return value
