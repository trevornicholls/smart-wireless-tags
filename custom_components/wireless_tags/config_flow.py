"""Native sign-in. Only this integration's own account can be verified."""
import probatio as vol

from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from . import account, session as api
from .language import messages
from .names import isolate, literal
from .legacy import DOMAIN, competing, core_detected
from homeassistant.components import persistent_notification

LOGIN = vol.Schema({vol.Required("username"): str,
                    vol.Required("password"): TextSelector(TextSelectorConfig(
                        type=TextSelectorType.PASSWORD, autocomplete="current-password"))})

CHANGE = vol.Schema({vol.Required("username"): str,
                     vol.Required("password"): TextSelector(TextSelectorConfig(
                        type=TextSelectorType.PASSWORD, autocomplete="current-password")),
                     vol.Required("change_account", default=False): bool})
CONFIRM = vol.Schema({vol.Required("confirm", default=False): bool})


class WirelessTagsFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return ContactOptions()

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        await self.async_set_unique_id(DOMAIN)
        if competing(self.hass):
            return self.async_abort(reason="active_legacy")
        return await self.async_step_account()

    async def async_step_account(self, user_input=None):
        return await self._login("account", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._login("reauth_confirm", user_input, self._get_reauth_entry())

    async def async_step_reconfigure(self, user_input=None):
        return await self._login("reconfigure", user_input, self._get_reconfigure_entry())

    def _review(self, errors=None):
        return self.async_show_form(step_id="confirm_switch", data_schema=CONFIRM,
            errors=errors or {}, description_placeholders={"inventory": self._proposal.summary})

    async def async_step_confirm_switch(self, user_input=None):
        if user_input is None:
            return self._review()
        if user_input.get("confirm") is not True:
            self._proposal = None
            return self.async_abort(reason="cancelled")
        return await self._login("confirm_switch", self._proposal.credentials, self._get_reconfigure_entry())

    async def _login(self, step, data, entry=None):
        if competing(self.hass):
            return self.async_abort(reason="active_legacy")
        if entry is not None and getattr(entry, "disabled_by", None) is not None:
            return self.async_abort(reason="disabled")
        if entry is None and self._async_current_entries():
            return self.async_abort(reason="already_configured")
        errors = {}
        if data is None:
            self._revision = getattr(entry, "modified_at", None)
        else:
            # Displaying or abandoning a form never touches the current session.
            lock = api.access_lock(self.hass)
            if lock.locked() or api.pending(self.hass):
                errors["base"] = "busy"
            else:
                async with lock:
                    try:
                        result = await self._submit(step, data, entry)
                        if result.get("step_id") != "confirm_switch":
                            self._proposal = None
                        return result
                    except api.Failure as exc:
                        if getattr(entry, "disabled_by", None) is not None:
                            return self.async_abort(reason="disabled")
                        errors["base"] = exc.kind
                        if exc.status is not None:
                            tr = await messages(self.hass)
                            persistent_notification.async_create(self.hass,
                                tr("diagnostic", stage=exc.operation, status=exc.status, reason=exc.kind),
                                title=tr("diagnostic_title"), notification_id=DOMAIN + "_setup")
        if step == "confirm_switch":
            if errors.get("base") == "busy":
                return self._review(errors)
            self._proposal = None
            step = "reconfigure"
        advice = {}
        if step == "account":
            tr = await messages(self.hass)
            advice["account_advice"] = tr("core_advice" if core_detected(self.hass) else "advice")
        return self.async_show_form(step_id=step, data_schema=CHANGE if step=="reconfigure" else LOGIN, errors=errors,
                                    description_placeholders=advice)

    async def _submit(self, step, data, entry):
        """Validate once under the same lock as setup, polling and recovery."""
        runtime = getattr(entry, "runtime_data", None)
        revision = getattr(entry, "modified_at", None)
        was_running = runtime is not None and not runtime.stopped
        def changed():
            return entry is not None and (
                self.hass.config_entries.async_get_entry(entry.entry_id) is not entry
                or getattr(entry, "runtime_data", None) is not runtime
                or getattr(entry, "modified_at", None) != revision
                or (was_running and runtime.stopped))

        confirming = step == "confirm_switch"
        switching = confirming or (step == "reconfigure" and data.get("change_account") is True)
        credentials = {key: data[key] for key in ("username", "password")}
        name, password = credentials["username"], credentials["password"]
        if (type(name) is not str or not 0 < len(name) <= 254 or not name.isprintable()
                or name.strip() != name or type(password) is not str or not 0 < len(password) <= 1024):
            raise api.Failure("invalid_auth", api.Trace())
        if entry is not None:
            if changed() or not entry.unique_id or revision != getattr(self, "_revision", revision):
                return self.async_abort(reason="changed")
            if any(other.entry_id != entry.entry_id for other in self._async_current_entries()):
                return self.async_abort(reason="already_configured")
            api.check_login(self.hass)
            if runtime and not runtime.stopped:
                # An ambiguous failed login may never become active on its own.
                # Let the user correct it between attempts, respecting cooldowns.
                if (not runtime.streams.ready or runtime.status in ("starting", "expired", "rate_limited")
                        or (runtime.status == "backoff" and runtime.session is not None)):
                    raise api.Failure("busy", api.Trace())
                if runtime.session:
                    runtime.check_cooldown()
                # Drain the old reader before a second sign-in. Keep its
                # timer so a failed or cancelled attempt resumes saved data.
                await runtime.disconnect()

        if changed():
            return self.async_abort(reason="changed")
        if switching:
            return await self._switch(entry, runtime, credentials, confirming, changed)
        session, snapshot = await api.request(
            self.hass, credentials, account.owner(entry) if entry else None, entry=entry)
        try:
            if entry is None:
                await self.async_set_unique_id(session.owner)
                self._abort_if_unique_id_configured()
                if self._async_current_entries():
                    return self.async_abort(reason="already_configured")
            elif getattr(entry, "disabled_by", None) is not None:
                return self.async_abort(reason="disabled")
            elif changed() or session.owner != account.owner(entry):
                return self.async_abort(reason="changed")
            if competing(self.hass):
                return self.async_abort(reason="active_legacy")
            persistent_notification.async_dismiss(self.hass, DOMAIN + "_setup")
            persistent_notification.async_dismiss(self.hass, DOMAIN + "_paused")
            api.handoff(self.hass, session, snapshot)
            if entry is None:
                result = self.async_create_entry(title="Wireless Tags", data=credentials)
            else:
                result = self._save_credentials(
                    entry, runtime, credentials,
                    reason="reauth_successful" if step == "reauth_confirm"
                    else "reconfigure_successful")
                if runtime:
                    runtime.cancel_work()
            session = None  # Reload owns the short-lived handoff.
            return result
        finally:
            if session:
                api.take(self.hass, session.owner)
                await api.close(session)

    def _save_credentials(self, entry, runtime, updates, reason):
        # End the local options subscription before the synchronous handoff.
        # HA's flow helper alone reloads, even on an unchanged reauth.
        listening = runtime is not None and not runtime.stopped
        if listening:
            runtime.stop_listening()
        try:
            return self.async_update_reload_and_abort(
                entry, data_updates=updates, reload_even_if_entry_is_unchanged=True,
                reason=reason)
        except BaseException:
            if listening:
                runtime.listen_for_options()
            raise

    async def _switch(self, entry, runtime, credentials, confirming, changed):
        # No candidate client stays open while the user considers the proposal.
        session = None
        previous = self._proposal if confirming else None
        try:
            session, inventory = await api.request(self.hass, credentials,
                previous.account if previous else None, entry=entry, switching=True)
            if changed() or not api.can_send(self.hass, entry):
                return self.async_abort(reason="changed")
            tr = await messages(self.hass)
            if changed() or not api.can_send(self.hass, entry):
                return self.async_abort(reason="changed")
            proposal = account.compare(self.hass, entry, session.owner, credentials, inventory, tr)
            if not previous or proposal.signature != previous.signature:
                self._proposal = proposal
                return self._review({"base":"inventory_changed"} if previous else None)

            api.handoff(self.hass, session, inventory)
            try:
                result = self._save_credentials(
                    entry, runtime, {**credentials, "account_key": session.owner},
                    reason="switch_successful")
            except BaseException:
                api.take(self.hass, session.owner)
                raise
            session = None
            if runtime:
                runtime.withdraw()
            return result
        finally:
            await api.close(session)
            # Reconnect the saved account immediately through the existing
            # scheduler. A failed restoration follows the usual recovery rules.
            if (runtime and not runtime.stopped and runtime.timer and not runtime.session
                    and runtime.status == "active" and api.can_send(self.hass, entry)):
                runtime.timer()
                runtime.schedule(0)


class ContactOptions(OptionsFlow):
    """Edit one contact budget at a time without opening a new session."""

    async def async_step_init(self, user_input=None):
        runtime = getattr(self.config_entry, "runtime_data", None)
        tr = await messages(self.hass)
        choices = {"account": tr("account_default")}
        if runtime:
            for uid, tag in runtime.data.tags.items():
                manager = runtime.data.managers.get(tag.manager)
                label = manager.name if manager else tr("unknown_manager")
                choices[uid] = f"{isolate(tag.name)} · {isolate(label)} · {uid[-6:]}"
        if user_input and user_input.get("scope") in choices:
            self.scope = user_input["scope"]
            self.label = literal(choices[self.scope])
            return await self.async_step_limit()
        return self.async_show_form(step_id="init", data_schema=vol.Schema({
            vol.Required("scope"): vol.In(choices)}))

    async def async_step_limit(self, user_input=None):
        options = dict(self.config_entry.options)
        limits = dict(options.get("silence", {}))
        errors = {}
        if user_input is not None:
            value = user_input.get("minutes")
            if type(value) is int and 0 <= value <= 525600:
                if value:
                    limits[self.scope] = value
                else:
                    limits.pop(self.scope, None)
                return self.async_create_entry(title="", data={**options, "silence": limits})
            errors["base"] = "invalid_limit"
        return self.async_show_form(step_id="limit", errors=errors,
            description_placeholders={"scope": self.label},
            data_schema=vol.Schema({
                vol.Required("minutes", default=limits.get(self.scope, 0)): int}))
