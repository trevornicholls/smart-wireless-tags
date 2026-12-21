"""One account coordinator. No background traffic without an approved schedule."""
import asyncio
import logging
from math import ceil
from dataclasses import replace
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import client, adapter, session as api
from homeassistant.helpers.event import async_call_later
from .legacy import DOMAIN
from .contact import Monitor, notify
from .language import messages
from .streams import Streams
from .account import owner


def storage(hass, entry):
    return Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", atomic_writes=True)


CHANNELS = ("temperature", "humidity", "illuminance")


def restrict(tag, reason):
    v = tag.values
    for channel in CHANNELS:
        if channel in v:
            v[channel] = None
            if v.get(channel + "_quality") == "reported":
                v[channel + "_quality"] = reason
    # Loss, an explicit alarm and disarming may still be reported. Never
    # convert lost evidence to a healthy, armed or safely closed state.
    for key in ("opening", "motion", "armed", "low_battery", "presence", "out_of_range"):
        if key in v and (reason == "replay" or (key, v[key]) not in
                (("low_battery", True), ("out_of_range", True), ("presence", False), ("armed", False))):
            v[key] = None


def expire_contact(tag):
    tag.values["record_status"] = "stale contact"
    restrict(tag, "stale contact")


class Ledger:
    """A vendor record can repeat. Never manufacture a new sample clock."""

    def __init__(self):
        self.records = {}
        self.known = set()
        self.warnings = set()
        self.interrupted = set()
        self.motion_mode = set()
        self.inventory = client.Inventory({}, {}, False)

    def gap(self):
        self.interrupted.update(self.records)
        self.motion_mode.clear()

    def checkpoint(self):
        return {"records": dict(self.records), "warnings": sorted(self.warnings),
                "interrupted": sorted(self.interrupted), "known": sorted(self.known)}

    def observe(self, tag):
        uid, tick, v = tag.uid, tag.record_time, tag.values
        old = self.records.get(uid)
        if tick is None:
            self.motion_mode.discard(uid)
            self.interrupted.add(uid)
            v["record_status"] = "marker unknown"
            restrict(tag, "marker unknown")
            return
        if old and tick < old[0]:
            self.interrupted.add(uid)
            self.motion_mode.discard(uid)
            v["record_status"] = "replay"
            restrict(tag, "replay")
            for k in list(v):
                if k.startswith("reported_") or k in ("event_code", "battery", "voltage", "signal", "tx", "battery_threshold"):
                    v[k] = None
            return

        # Per-channel fingerprints prevent a conflicting value at the same
        # marker from tainting independent channels. Keep no raw readings.
        same = bool(old and tick == old[0])
        digests = {}
        v["record_status"] = "repeated" if same else "advanced" if old else "first observation"
        if not same:
            self.interrupted.discard(uid)
        if not tag.online:
            self.interrupted.add(uid)
        for channel in CHANNELS:
            if channel not in v:
                continue
            key = "reported_" + channel
            reading = v[key]
            digest = client.key("record", repr((tag.manager, reading)))
            if same and old[1].get(channel) != digest:
                digest = "conflict"
                v[key] = None
                if reading is not None:
                    v[channel + "_quality"] = "conflict"
            elif uid + "_" + channel in self.warnings:
                v[channel + "_quality"] = "stale warning"
            elif tag.online:
                v[channel] = reading
            digests[channel] = digest

        # A timeout can clear an observed motion channel. "Armed" alone
        # says nothing about position or movement. Never carry a role across gaps.
        code = v.get("event_code")
        if code == 6 and uid in self.motion_mode and "opening" not in v:
            v["motion"] = False
        if tag.online and v.get("motion") is not None:
            self.motion_mode.add(uid)
        else:
            self.motion_mode.discard(uid)
        for key in ("opening", "motion"):
            state = str(v.get(key))
            if same and old[1].get(key) != state:
                state = "conflict"
                if key in v:
                    v[key] = None
                if key == "motion":
                    self.motion_mode.discard(uid)
            digests[key] = state
        self.records[uid] = [tick, digests]
        if uid in self.interrupted:
            self.motion_mode.discard(uid)
            v["record_status"] = "offline" if not tag.online else "awaiting new record"
            restrict(tag, v["record_status"])

    def apply(self, snapshot):
        for tag in snapshot.tags.values():
            self.observe(tag)
        if snapshot.coverage != "Scope unknown":
            missing = self.known - snapshot.managers.keys()
            self.known.update(snapshot.managers)
            if missing:
                snapshot = replace(snapshot, coverage="Partial", issues=snapshot.issues + len(missing))
        if not snapshot.complete:
            old = self.inventory
            managers = {uid: replace(m, online=None, access="Unknown", coverage="Manager missing")
                        for uid, m in old.managers.items()} | snapshot.managers
            tags = dict(snapshot.tags)
            for uid, tag in old.tags.items():
                if uid not in tags:
                    # A partial response cannot revoke membership or prove a current reading.
                    self.interrupted.add(uid)
                    self.motion_mode.discard(uid)
                    values = dict.fromkeys(tag.values)
                    tags[uid] = client.Tag(uid, tag.name, tag.manager, False, tag.model, values,
                                           name_fallback=tag.name_fallback)
            snapshot = replace(snapshot, managers=managers, tags=tags)
        self.inventory = snapshot
        return snapshot


class Runtime(DataUpdateCoordinator):
    """HA drives initial setup. One completion-relative timer owns later reads."""

    def __init__(self, hass, entry):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN, config_entry=entry)
        self.entry = entry
        self._unsubscribe = None
        self.owner = owner(entry)
        self.session = None
        self.streams = Streams(self)
        self.store = storage(hass, entry)
        self.ledger = Ledger()
        self.monitor = Monitor()
        self.contact = self.monitor.views
        self.saved = None
        self.lock = api.access_lock(hass)
        self.stopped = False
        self.refreshed = None
        self.timer = self.expiry_timer = None
        self.pending_read = None
        self.status = "starting"
        self.updates = self.failures = 0
        self.recovered_at = None
        self.problem = None
        self.data = self.ledger.inventory

    async def prepare(self):
        saved = await self.store.async_load()
        if saved is not None:
            client.check(type(saved) is dict)
            if saved.get("owner") != self.owner and "account_key" in self.entry.data:
                # Never import the previous account's contact clock or incidents.
                return
            client.check(saved.get("owner") == self.owner)
            self.monitor.restore(saved)
            records = saved.get("records", {})
            client.check(type(records) is dict)
            for uid, value in records.items():
                client.check(type(uid) is str and type(value) is list and len(value) == 2
                             and type(value[0]) is int and type(value[1]) in (str,dict))
                # Older combined fingerprints cannot confirm individual channels.
                if isinstance(value[1], str):
                    value[1] = {}
            self.ledger.records = records
            for name in ("known", "warnings", "interrupted"):
                items = saved.get(name, [])
                client.check(type(items) is list and all(type(x) is str for x in items))
                setattr(self.ledger, name, set(items))

    async def accept(self, snapshot):
        if "account_key" in self.entry.data:
            # Registry membership survives. A missing permission or ambiguous
            # snapshot must never revive a cached event or last contact.
            if self.session and self.session.revoked:
                snapshot = replace(snapshot, tags={k:t for k,t in snapshot.tags.items()
                                                   if k not in self.session.revoked})
            self.ledger.inventory = client.Inventory({}, {}, False)
            for uid in self.monitor.tags.keys() - snapshot.tags.keys():
                self.monitor.tags.pop(uid)
                self.ledger.motion_mode.discard(uid)
            self.monitor.outages.intersection_update(snapshot.managers)
        data = self.ledger.apply(snapshot)
        registry = dr.async_get(self.hass)

        def register(uid, name, model, **fields):
            # Own only the integration defaults. HA keeps name_by_user, area,
            # labels and entity overrides independently of the reported name.
            defaults = dict(name=name, manufacturer="CAO Gadgets LLC", model=model, **fields)
            device = registry.async_get_or_create(config_entry_id=self.config_entry.entry_id,
                identifiers={(DOMAIN, uid)}, **defaults)
            changes = {k: v for k, v in defaults.items() if getattr(device, k, None) != v}
            if changes:
                registry.async_update_device(device.id, **changes)
            return device.id

        hubs = {m.uid: register(m.uid, m.name, "Wireless Tag Manager")
                for m in data.managers.values()}
        for tag in data.tags.values():
            # Retire the previous raw revision display without exposing a serial.
            register(tag.uid, tag.name, tag.model, via_device_id=hubs[tag.manager], hw_version=None)
        return data

    async def _async_update_data(self):
        # A manual entity update must never initiate a separate login or
        # mark failed polling as healthy.
        if self.status != "active":
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="polling")
        return self.data

    def schedule(self, delay=60):
        if not self.stopped:
            self.timer = async_call_later(self.hass, delay, self.refresh_once)

    async def check_expiry(self, observed=False):
        if self.expiry_timer:
            self.expiry_timer()
            self.expiry_timer = None
        if self.stopped:
            return
        delay, alarms = self.monitor.evaluate(self.entry, self.data,
            observed=observed, service=self.status == "active")
        for uid, view in self.contact.items():
            tag = self.data.tags[uid]
            if view["stale"] and tag.values.get("record_status") in (
                    "repeated", "first observation", "advanced"):
                expire_contact(tag)
        checkpoint = {"owner": self.owner, **self.ledger.checkpoint(),
                      **self.monitor.checkpoint()}
        if checkpoint != self.saved:
            await self.store.async_save(checkpoint)
            self.saved = checkpoint
        if not self.stopped:
            if alarms:
                tr = await messages(self.hass)
                if self.stopped:
                    return
                notify(self.hass, self.entry, alarms, tr)
            if self.contact:
                self.expiry_timer = async_call_later(self.hass, delay, self.expire)

    async def expire(self, now=None):
        async with self.lock:
            if self.stopped:
                return
            await self.check_expiry()
            self.async_update_listeners()

    def listen_for_options(self):
        async def changed(hass, entry):
            if not self.stopped:
                await self.options_changed()

        self._unsubscribe = self.entry.add_update_listener(changed)

    def stop_listening(self):
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    async def options_changed(self):
        # Local deadlines only. Never reload a session on a preference change.
        if getattr(self.entry, "disabled_by", None) is not None:
            await self.stop()
        else:
            await self.expire()

    async def disconnect(self):
        session, self.session = self.session, None
        if not self.stopped:
            for db in self.streams.tasks:
                self.streams.gap(db, "blocked")
        try:
            await self.streams.cancel(self.streams.tasks)
        finally:
            if self.stopped:
                self.streams.overlay.clear()
            await api.close(session)

    def request_enabled(self):
        return not self.stopped and api.can_send(self.hass, self.entry)

    async def read(self):
        if not self.request_enabled():
            raise api.Failure("legacy", api.Trace())
        pending = api.take(self.hass, self.owner) if not self.session else None
        if pending:
            # The setup flow signed in before the HA entry existed.
            pending[0].guard = self.request_enabled
            return pending
        try:
            return await api.request(self.hass, self.entry.data, self.owner,
                                     self.session, managers=self.updates % 15 == 0, entry=self.entry)
        except api.Failure as err:
            if self.stopped or err.kind != "expired" or not self.session:
                raise
            self.check_cooldown()
            await self.disconnect()
            if self.recovered_at is not None and adapter.tick() - self.recovered_at < 1800:
                raise
            self.recovered_at = adapter.tick()
            return await api.request(self.hass, self.entry.data, self.owner, entry=self.entry)

    def check_cooldown(self):
        # A parallel 429 can arrive while a different request is expiring.
        remaining = self.session.cooldown - adapter.tick()
        if remaining > 0:
            raise api.Failure("rate_limited", api.Trace(op="session", status=429,
                                                        retry_after=ceil(remaining)))

    @staticmethod
    def retryable(error):
        return error.kind in ("cannot_connect", "invalid_response", "sign_in",
                              "expired", "rate_limited")

    async def failed(self, error):
        # A transport failure does not invalidate a confirmed contact fingerprint.
        # Preserve actual range loss, partial inventory and replay holds in Ledger.
        delay = error.retry_after or 0
        if error.kind == "expired":
            delay = 1800
        elif error.operation == "login" and error.status == 500:
            delay = max(delay, 120)
        self.problem = api.Failure(error.kind, api.Trace(op=error.operation, status=error.status,
                                                       retry_after=delay or None))
        self.failures += 1
        if not self.updates:
            return
        retry = self.retryable(error)
        self.status = error.kind if error.kind in ("rate_limited", "expired") or not retry else "backoff"
        if "account_key" in self.entry.data and error.kind in (
                "forbidden", "invalid_auth", "wrong_account", "route", "expired"):
            self.clear_scope()
        already_failed = not self.last_update_success
        try:
            await self.check_expiry()
        except Exception:
            # A failed checkpoint must not leave the vendor session polling.
            self.status = "storage_error"
            retry = False
        self.async_set_update_error(UpdateFailed(translation_domain=DOMAIN, translation_key="refresh",
                                                 translation_placeholders={"status": self.status}))
        if already_failed:
            self.async_update_listeners()
        if retry:
            if error.kind == "rate_limited":
                # Retain valid credentials and cookie, pause all route readers.
                for db in self.streams.tasks:
                    self.streams.gap(db, "backoff")
                await self.streams.cancel(self.streams.tasks)
            elif error.kind == "expired":
                await self.disconnect()
            self.schedule(max(delay, min(900, 60 * 2**min(self.failures, 4))))
            return
        await self.disconnect()
        if error.kind == "invalid_auth":
            self.entry.async_start_reauth(self.hass, data={})
        else:
            from homeassistant.components import persistent_notification
            tr = await messages(self.hass)
            key = {"legacy": "legacy", "forbidden": "forbidden"}.get(error.kind, "paused")
            persistent_notification.async_create(self.hass, tr(key),
                title=tr("paused_title"), notification_id=DOMAIN + "_paused")

    async def refresh_once(self, now=None, *, stream_error=None):
        if getattr(self.entry, "disabled_by", None) is not None:
            await self.stop()
            return
        ticket = self.timer
        async with self.lock:
            if self.stopped or (not stream_error and ticket is not self.timer):
                return
            if stream_error:
                source, failure = stream_error
                if source is not self.session:
                    return
                if self.timer:
                    self.timer()
            self.timer = None
            previous = self.session
            started = self.streams.serial
            try:
                if stream_error:
                    if failure.kind == "expired":
                        self.check_cooldown()
                    if (failure.kind != "expired" or (self.recovered_at is not None
                            and adapter.tick() - self.recovered_at < 1800)):
                        raise failure
                    self.recovered_at = adapter.tick()
                    await self.disconnect()
                self.pending_read = self.hass.async_create_task(self.read())
                try:
                    self.session, fresh = await self.pending_read
                except asyncio.CancelledError:
                    if self.stopped:
                        return
                    raise
                finally:
                    self.pending_read = None
                if self.stopped:
                    await self.disconnect()
                    return
                data = await self.accept(fresh)
                # Reauthentication closed the old readers before fetching this
                # snapshot. Its own disconnect is not a later push.
                if previous is not self.session:
                    started = self.streams.serial
                self.streams.reconcile(data, started)
                self.refreshed = adapter.utc().isoformat()
                self.status = "active"
                self.failures = 0
                self.problem = None
                self.updates += 1
                self.data = data
                await self.check_expiry(observed=True)
                if not self.stopped:
                    self.async_set_updated_data(data)
                    self.schedule()
                    await self.streams.sync()
            except api.Failure as err:
                if getattr(self.entry, "disabled_by", None) is not None:
                    self.cancel_work()
                    await self.disconnect()
                elif not self.stopped:
                    await self.failed(err)
            except Exception:
                if not self.stopped:
                    await self.failed(api.Failure("local_error", api.Trace(op="runtime")))

    def clear_scope(self):
        self.streams.overlay.clear()
        self.contact.clear()
        self.refreshed = None
        self.data = self.ledger.inventory = client.Inventory({}, {}, False)
        self.monitor.tags.clear()
        self.monitor.outages.clear()

    def withdraw(self):
        """Invalidate every old value synchronously before HA reloads the entry."""
        from homeassistant.components import persistent_notification
        self.cancel_work()
        affected = set(self.data.tags) | set(self.data.managers)
        self.clear_scope()
        for uid in affected:
            persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_{self.entry.entry_id}_{uid}")
        self.async_update_listeners()

    def cancel_work(self):
        self.stopped = True
        self.status = "stopped"
        if self.pending_read is not None:
            self.pending_read.cancel()
        if self.expiry_timer:
            self.expiry_timer()
            self.expiry_timer = None
        if self.timer:
            self.timer()
            self.timer = None

    async def stop(self, event=None):
        self.cancel_work()
        async with self.lock:
            await self.disconnect()
            self.ledger.gap()
            self.status = "stopped"
