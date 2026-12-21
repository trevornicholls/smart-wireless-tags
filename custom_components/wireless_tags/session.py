"""One in-memory session per entry. Keep HTTP details out of HA diagnostics."""
import asyncio
from contextvars import ContextVar
from dataclasses import dataclass, field
import logging
from math import ceil

from homeassistant.helpers.event import async_call_later
from . import adapter, client
from .legacy import DOMAIN, competing

_PENDING = DOMAIN + ".handoff"
_PRIVATE = ContextVar("wireless_tags_request", default=False)


def access_lock(hass):
    # One account per installation. This lock survives entry setup and reload.
    return hass.data.setdefault(DOMAIN + ".access", asyncio.Lock())


def pending(hass):
    return bool(hass.data.get(_PENDING))


def defer_login(hass, seconds):
    key = DOMAIN + ".login_after"
    hass.data[key] = max(hass.data.get(key, 0), adapter.tick() + seconds)


def check_login(hass):
    delay = hass.data.get(DOMAIN + ".login_after", 0) - adapter.tick()
    if delay > 0:
        raise Failure("rate_limited", Trace(status=429, retry_after=ceil(delay)))


def _other_requests(record):
    return not _PRIVATE.get()


# Debug traces can include Set-Cookie headers. Filter this task only.
for _name in ("httpx2", "httpcore2", "httpcore2.http11", "httpcore2.connection",
              "httpcore.http11", "httpcore.connection", "httpcore", "httpx"):
    logging.getLogger(_name).addFilter(_other_requests)


@dataclass
class Trace:
    op: str = "login"
    rule: str = "transport"
    status: int | None = None
    metadata_conflict: list = field(default_factory=list)
    count: int = 0
    retry_after: int | None = None


class Failure(Exception):
    def __init__(self, kind, trace):
        super().__init__(kind)
        self.kind = kind
        self.status = trace.status
        self.operation = trace.op
        self.retry_after = trace.retry_after


def classify(trace, exc):
    if trace.rule == "legacy":
        return "legacy"
    if trace.rule == "wrong_account":
        return "wrong_account"
    if trace.status == 429:
        return "rate_limited"
    if trace.rule in ("login_401", "service_auth", "session_expired"):
        return "invalid_auth" if trace.op == "login" else "expired"
    if trace.op == "login" and trace.rule == "service_negative":
        return "sign_in"
    if trace.rule in ("metadata_conflict", "database", "redirect", "request_url", "response_url"):
        return "route"
    if trace.status == 403:
        return "forbidden"
    if isinstance(exc, (TimeoutError, adapter.http.TransportError, OSError)) or (
            trace.status in (408, 500, 502, 503, 504)):
        return "cannot_connect"
    return "invalid_response"


async def close(session):
    if session:
        try:
            await session.close()
        except Exception:
            pass


def can_send(hass, entry):
    return getattr(entry, "disabled_by", None) is None and not competing(hass)


async def request(hass, credentials, expected=None, session=None, managers=False, *, entry=None, switching=False):
    trace = session.trace if session else Trace()
    token = _PRIVATE.set(True)
    try:
        if not can_send(hass, entry):
            raise Failure("legacy", trace)
        if session:
            inventory = await session.discover(managers)
        else:
            check_login(hass)
            username = client.text(credentials["username"])
            password = credentials["password"]
            client.check(type(password) is str and 0 < len(password) <= 1024)
            backend = await hass.async_add_executor_job(adapter.transport)
            session = adapter.Session(username, backend, trace, lambda: can_send(hass, entry))
            session.switched = switching or (entry is not None and "account_key" in entry.data)
            _, inventory = await session.run(password, expected)
        return session, inventory
    except asyncio.CancelledError:
        await close(session)
        raise
    except Failure:
        raise
    except Exception as exc:
        failure = Failure(classify(trace, exc), trace)
        if failure.kind == "rate_limited" and failure.retry_after:
            defer_login(hass, failure.retry_after)
    finally:
        _PRIVATE.reset(token)
    raise failure


def handoff(hass, session, snapshot):
    # Avoid signing in twice during setup. An abandoned flow loses its session.
    pending = hass.data.setdefault(_PENDING, {})
    owner = session.owner

    async def expire(_):
        if pending.get(owner, (None,))[0] is session:
            pending.pop(owner)
            await close(session)

    old = pending.pop(owner, None)
    if old:
        old[2]()
        hass.async_create_task(close(old[0]))
    pending[owner] = (session, snapshot, async_call_later(hass, 45, expire))


def take(hass, owner):
    saved = hass.data.get(_PENDING, {}).pop(owner, None)
    if saved:
        saved[2]()
        return saved[:2]
    return None
