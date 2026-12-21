"""Normalise authenticated groups without treating a list as proof of completeness."""
from collections import Counter
from dataclasses import dataclass, field, replace
from uuid import UUID

from .client import (Inventory, Invalid, Unavailable, check, decode_tag, local_slot,
                     positive, scope, text)


@dataclass(frozen=True, repr=False)
class GroupPage:
    # Session evidence, separate from provider JSON. Keys are (manager, canonical UUID).
    route: tuple
    body: dict
    evidence: dict = field(default_factory=dict)


NORMALIZED = {"capabilities"}


def binding(row, mac, manager, email, account):
    scope(row, email, account, allow_link=True)
    check(row.get("mac", mac) == mac and row.get("canRead", True) is True)
    check(positive(row.get("dbid", manager.route[1])) == manager.route[1])
    if "linkedToMac" in row:
        check((row["linkedToMac"] in (None, "") and manager.linked is None)
              or row["linkedToMac"] == manager.linked)


async def discover_groups(reader, managers, email, account):
    pages, failures = {}, {}
    for route in dict.fromkeys(m.route for m in managers.values()):
        try:
            page = await reader(route)
            check(isinstance(page, GroupPage) and type(page.route) is tuple
                  and len(page.route) == 2 and page.route == route)
            positive(page.route[1])
            check(type(page.body) is dict and set(page.body) == {"d"})
            check(type(page.body["d"]) is list and type(page.evidence) is dict)
            pages[route] = page
        except (OSError, Unavailable):
            failures[route] = "Route unavailable"
        except Invalid:
            failures[route] = "Route rejected"
    if managers and not pages:
        if "Route rejected" in failures.values():
            raise Invalid
        raise Unavailable

    status = {mac: failures.get(m.route, "Group missing") for mac, m in managers.items()}
    claims, slots = Counter(), Counter()
    groups, entries = {}, []
    issues = total = 0
    check(sum(len(p.body["d"]) for p in pages.values()) <= 1000)
    for route, page in pages.items():
        for group in page.body["d"]:
            try:
                check(type(group) is dict)
                mac = text(group.get("mac"))
                check(mac in managers and managers[mac].route == route)
            except Invalid:
                issues += 1
                continue
            # Count candidate identities before dropping duplicate groups.
            # A second parent must not win merely because the first was ambiguous.
            rows = group.get("tags")
            if type(rows) is list:
                total += len(rows)
                check(total <= 10000)
                for candidate in rows:
                    if type(candidate) is dict and type(candidate.get("uuid")) is str:
                        claims[candidate["uuid"].lower()] += 1
            if mac in groups:
                status[mac] = "Duplicate group"
                issues += 1
                continue
            groups[mac] = (group, page)
            status[mac] = "Received"

    for mac, (group, page) in groups.items():
        if status[mac] != "Received":
            continue
        manager = managers[mac]
        try:
            binding(group, mac, manager, email, account)
            rows = group.get("tags")
            check(type(rows) is list)
        except Invalid:
            status[mac] = "Group rejected"
            issues += 1
            continue
        if not rows:
            status[mac] = "Empty group"
        for row in rows:
            try:
                check(type(row) is dict)
                raw = text(row.get("uuid"))
                parsed = UUID(raw)
                uid = str(parsed)
                check(parsed.int and uid == raw.lower())
                address = (mac, local_slot(row.get("slaveId")))
                slots[address] += 1
                binding(row, mac, manager, email, account)
                # A row cannot certify its own capabilities, timestamps or alarms.
                facts = page.evidence.get((mac, uid), {})
                check(type(facts) is dict and facts.keys() <= NORMALIZED)
                data = {k: v for k, v in row.items() if k not in NORMALIZED}
                tag = decode_tag(data | facts, manager, uid)
                binding_key = (mac, manager.route[1], address[1], uid,
                               row.get("tagType"), row.get("rev"))
                entries.append((uid, address, replace(tag, binding=binding_key)))
            except (Invalid, ValueError):
                status[mac] = "Rows rejected"
                issues += 1

    tags = {}
    for uid, address, tag in entries:
        if claims[uid] != 1 or slots[address] != 1:
            status[address[0]] = "Identity conflict"
            issues += 1
        else:
            tags[tag.uid] = tag
    hubs = {m.uid: replace(m, coverage=status[mac]) for mac, m in managers.items()}
    if issues or any(s not in ("Received", "Empty group") for s in status.values()):
        coverage = "Partial"
    elif not hubs:
        coverage = "No managers returned"
    elif not tags:
        coverage = "Empty groups"
    else:
        coverage = "Groups received"
    # This says nothing about accounts or groups the service did not disclose.
    return Inventory(hubs, tags, False, coverage, issues)
