"""Entry-owned Comet readers. Only the event fields are overlaid on snapshots."""
import asyncio
from dataclasses import dataclass, replace

from . import adapter as a, client, comet, session as api

FIELDS = ("opening", "motion", "armed", "event_code")
BACKOFF = (2, 5, 15, 30, 60, 120, 240, 480, 900)


@dataclass(frozen=True, repr=False)
class Evidence:
    serial: int
    binding: tuple
    role: str | None
    floor: int
    values: dict
    gap: bool = False
    previous: dict | None = None


def event_fields(tag):
    return {k:tag.values[k] for k in FIELDS if k in tag.values}


def apply_fields(tag, values):
    for key in FIELDS:
        tag.values.pop(key, None)
    tag.values.update(values)


class Streams:
    def __init__(self, runtime):
        self.runtime = runtime
        self.tasks = {}
        self.ready = False
        self.overlay = {}
        self.serial = self.gaps = self.rejected = self.changes = 0
        self.state = {}
        self.changed = None

    async def cancel(self, routes):
        cancelled = []
        for db in tuple(routes):
            task = self.tasks.pop(db)
            self.state.pop(db, None)
            if task is not asyncio.current_task():
                task.cancel()
                cancelled.append(task)
        if cancelled:
            await asyncio.gather(*cancelled, return_exceptions=True)

    async def sync(self):
        r = self.runtime
        if not self.ready or not r.session or not r.request_enabled():
            return
        routes = {m.route[1] for m in r.session.scope[0].values() if m.route[0] == a.ROOT}
        paused = {db for db, task in self.tasks.items()
                  if task.done() and self.state.get(db) == "backoff"}
        await self.cancel((self.tasks.keys() - routes) | paused)
        for db in sorted(routes - self.tasks.keys()):
            if not r.request_enabled():
                break
            self.state[db] = "waiting"
            self.tasks[db] = r.entry.async_create_background_task(
                r.hass, self.run(r.session, db), "Wireless Tags cloud updates", eager_start=False)

    def publish(self, tag, changes):
        # Synchronous HA listeners must read this row before the next one.
        self.changed = (tag.uid, changes)
        try:
            self.runtime.async_update_listeners()
        finally:
            self.changed = None

    def gap(self, db, reason):
        if self.state.get(db) in ("backoff", "blocked"):
            return
        self.gaps += 1
        self.state[db] = reason
        for tag in self.runtime.data.tags.values():
            if tag.binding and tag.binding[1] == db and "event_code" in tag.values:
                saved = self.overlay.get(tag.uid)
                self.serial += 1
                empty = dict.fromkeys(event_fields(tag))
                previous = None
                if saved:
                    previous = saved.previous if saved.gap else saved.values
                self.overlay[tag.uid] = Evidence(
                    self.serial, tag.binding, tag.values["monitoring_mode"],
                    saved.floor if saved else tag.record_time or 0, empty,
                    gap=True, previous=previous)
                apply_fields(tag, empty)
                self.publish(tag, set(empty))

    def reconcile(self, data, started):
        # An in-flight read cannot replace a later delivery. Contact is a
        # lower bound only, never a unique event identifier or a sample clock.
        for uid, proof in list(self.overlay.items()):
            tag = data.tags.get(uid)
            if (not tag or tag.binding != proof.binding
                    or tag.values.get("monitoring_mode") != proof.role):
                self.overlay.pop(uid)
                continue
            if not tag.online or tag.values.get("record_status") not in (
                    "advanced", "repeated", "first observation"):
                continue
            marker = tag.record_time or 0
            # An equal marker can confirm an unchanged snapshot after a
            # stream gap, never override a conflicting push at that marker.
            confirmed = (proof.gap and (proof.previous is None
                         or proof.previous == event_fields(tag)))
            if (proof.serial > started or marker < proof.floor
                    or (marker == proof.floor and not confirmed)):
                apply_fields(tag, proof.values)
                if marker > proof.floor:
                    # Repeating the same delayed read is not new evidence.
                    self.overlay[uid] = replace(proof, floor=marker)
            else:
                self.overlay.pop(uid)

    def deliver(self, session, db, row):
        r = self.runtime
        client.check(not r.stopped and session is r.session and not session.closed)
        hubs, email, principal = session.scope
        client.scope(row, email, principal)
        mac = client.text(row.get("mac"))
        uuid = client.text(row.get("uuid")).lower()
        tag = r.data.tags.get(client.key("tag", uuid))
        slot = client.local_slot(row.get("slaveId"))
        client.check(mac in hubs and hubs[mac].route == (a.ROOT, db)
                     and client.positive(row.get("dbid", db)) == db
                     and tag and tag.binding and tag.binding[:4] == (mac, db, slot, uuid))
        trace = api.Trace(op="comet")
        a.note_metadata(row, trace)
        client.check(not trace.metadata_conflict)
        for name, expected in zip(("tagType", "rev"), tag.binding[4:]):
            if name in row:
                client.check(type(row[name]) is int and row[name] == expected)
        if session.switched and row.get("canRead") is False:
            # An earlier in-flight snapshot cannot reverse an explicit denial.
            # Only a subsequent inventory can supply a fresh binding.
            session.revoked.add(tag.uid)
            self.overlay.pop(tag.uid, None)
            r.data.tags.pop(tag.uid, None)
            r.monitor.tags.pop(tag.uid, None)
            r.contact.pop(tag.uid, None)
            r.ledger.motion_mode.discard(tag.uid)
            r.async_update_listeners()
            return
        client.check(row.get("canRead", True) is True)
        if "eventState" not in row or "monitoring_mode" not in tag.values:
            return
        client.check(tag.online and row.get("alive", True) is True
                     and row.get("OutOfRange", False) is False)
        marker = 0
        if "lastComm" in row:
            now = a.utc()
            stamp = a.filetime(row["lastComm"], now)
            client.check(stamp and stamp <= now)
            marker = int(row["lastComm"])
        old = self.overlay.get(tag.uid)
        floor = max(tag.record_time or 0, old.floor if old else 0)
        client.check(not marker or marker >= floor)
        if tag.values.get("record_status") not in ("advanced", "repeated", "first observation"):
            prior = r.ledger.records.get(tag.uid)
            client.check(marker > (prior[0] if prior else 0))
        role = tag.values["monitoring_mode"]
        code = row["eventState"]
        values = client.event_values(code, role)
        before = event_fields(tag)
        if role is None and code == 6 and type(code) is int and "motion" in before:
            values["motion"] = False
        if ((role == "Opening" and code in (2, 5, 6))
                or (role == "Motion" and code in (3, 4))):
            session.recheck.add(tag.binding)
        self.serial += 1
        self.overlay[tag.uid] = Evidence(self.serial, tag.binding, role,
                                          max(marker, floor), values)
        if before == values:
            return
        apply_fields(tag, values)
        self.changes += 1
        self.publish(tag, {k for k in FIELDS if (k in before) != (k in values)
                           or before.get(k) != values.get(k)})

    async def run(self, session, db):
        r = self.runtime
        errors = 0
        while r.session is session and not session.closed and r.request_enabled():
            try:
                rows = await comet.wait(session, db)
                if r.session is not session or session.closed or not r.request_enabled():
                    return
                self.state[db] = "listening"
                errors = 0
                for row in rows:
                    try:
                        self.deliver(session, db, row)
                    except (client.Invalid, a.VendorError, ValueError, OverflowError):
                        self.rejected += 1
                await asyncio.sleep(.05 if rows else 1)
            except api.Failure as error:
                if r.session is not session or not r.request_enabled():
                    return
                if error.kind in ("cannot_connect", "invalid_response"):
                    self.gap(db, "backoff")
                    if r.status == "backoff":
                        # A successful scheduled snapshot restarts this reader.
                        return
                    await asyncio.sleep(BACKOFF[min(errors, len(BACKOFF)-1)])
                    errors += 1
                    if r.status == "backoff":
                        return
                    continue
                self.gap(db, "blocked")
                if (error.kind in ("expired", "rate_limited", "route")
                        or (error.kind == "forbidden" and "account_key" in r.entry.data)):
                    await r.refresh_once(stream_error=(session, error))
                return
            except Exception:
                # No raw cloud payload, account ID, URL or transport exception in logs.
                self.gap(db, "blocked")
                return
