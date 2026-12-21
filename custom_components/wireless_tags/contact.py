"""Local contact deadlines. Only a newer usable vendor record can end silence."""
from datetime import UTC, datetime, timedelta
from homeassistant.components import persistent_notification
from . import adapter
from .legacy import DOMAIN
from .names import distinctions, label


def budget(options, uid):
    limits = options.get("silence", {})
    if not isinstance(limits, dict):
        return None, "unset"
    key = uid if uid in limits else "account"
    minutes = limits.get(key)
    if type(minutes) is not int or not 1 <= minutes <= 525600:
        return None, "unset"
    return minutes, "account" if key == "account" else "tag"


class Monitor:
    def __init__(self):
        self.tags = {}
        self.outages = set()
        self.views = {}

    def restore(self, saved):
        self.tags = saved.get("contact", {})
        self.outages = set(saved.get("outages", []))
        if not isinstance(self.tags, dict) or any(not isinstance(v, dict) for v in self.tags.values()):
            raise ValueError("Invalid contact checkpoint")

    def checkpoint(self):
        return {"contact": {k: dict(v) for k, v in self.tags.items()},
                "outages": sorted(self.outages)}

    def evaluate(self, entry, inventory, *, observed=False, service=True):
        now = adapter.utc()
        self.views.clear()
        alarms = []
        codes = distinctions({item.uid: item.name for items in (inventory.tags, inventory.managers)
                              for item in items.values()})
        delays = [60]
        for manager in inventory.managers.values():
            members = [t for t in inventory.tags.values() if t.manager == manager.uid]
            down = manager.uid in self.outages
            # Only explicit directory evidence can open or close an incident.
            if observed and manager.online is False and not down:
                self.outages.add(manager.uid)
                alarms.append((manager.uid, "manager_offline", label(manager.name, manager.uid, codes),
                               [label(t.name, t.uid, codes) for t in members]))
            elif observed and manager.online is True and down:
                self.outages.remove(manager.uid)
                alarms.append((manager.uid, "manager_online", label(manager.name, manager.uid, codes),
                               [label(t.name, t.uid, codes) for t in members]))
                for tag in members:
                    info = self.tags.setdefault(tag.uid, {})
                    info["grace"] = now.timestamp()
                    info.pop("notified", None)

        for uid, tag in inventory.tags.items():
            info = self.tags.setdefault(uid, {})
            info.setdefault("since", now.timestamp())
            limit, source = budget(entry.options, uid)
            problem = tag.values.get("record_status")
            usable = (service and tag.online and tag.record_time is not None
                      and problem in ("first observation", "advanced", "repeated"))
            previous = info.get("tick", 0)
            advanced = observed and usable and tag.record_time > previous
            if advanced:
                info["tick"] = tag.record_time
                if limit is None:
                    # An unmonitored interval cannot yield a recovery notification.
                    info.pop("notified", None)
                    info.pop("stale", None)
            at = None
            if info.get("tick"):
                try:
                    at = adapter.filetime(info["tick"], now)
                except (ValueError, OverflowError, adapter.VendorError):
                    pass
            clock_fault = bool(info.get("tick") and (at is None or at > now))
            if clock_fault:
                at = None
            age = (now - at).total_seconds() if at else None
            # A never-seen tag can exceed a waiting budget without acquiring a timestamp.
            start = at or datetime.fromtimestamp(info["since"], UTC)
            late = None
            if limit is None:
                status = "Monitoring incomplete"
            else:
                remaining = (start + timedelta(minutes=limit) - now).total_seconds()
                if not clock_fault and remaining <= 0:
                    info["stale"] = True
                elif advanced and at and remaining > 0:
                    info.pop("stale", None)
                if remaining > 0:
                    delays.append(remaining)
                if info.get("stale"):
                    late = True
                    status = "Stale contact" if at else "No usable contact within limit"
                elif clock_fault:
                    status = "Clock conflict"
                elif not service:
                    status = "Service unavailable"
                elif not usable or not at:
                    status = "Awaiting newer contact" if at else "Contact unknown"
                else:
                    late = False
                    status = "Within silence limit"

            self.views[uid] = {
                "last_contact": at, "contact_age": int(age // 60) if age is not None else None,
                "contact_status": status, "stale": late,
                "details": {"maximum_silence_min": limit, "limit_source": source,
                            "basis": "vendor lastComm", "measurement_age": "unverified",
                            "record_status": problem, "service_available": service}}
            if not limit or not service or tag.manager in self.outages:
                continue
            if "grace" in info:
                wait = info["grace"] + limit * 60 - now.timestamp()
                if wait > 0 and late is not False:
                    delays.append(wait)
                    continue
                info.pop("grace")
            if late and not info.get("notified"):
                info["notified"] = True
                alarms.append((uid, "late", label(tag.name, uid, codes), []))
            elif late is False and advanced and info.pop("notified", None):
                alarms.append((uid, "recovered", label(tag.name, uid, codes), []))
        return min(delays), alarms


def notify(hass, entry, alarms, tr):
    for uid, title, name, members in alarms:
        message = name + (" · " + ", ".join(members) if members else "")
        persistent_notification.async_create(
            hass, message, title=tr(title),
            notification_id=f"{DOMAIN}_{entry.entry_id}_{uid}")
