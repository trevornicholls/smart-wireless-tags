"""Strict allowlist. Exclude entries, account identifiers, readings and headers."""


async def async_get_config_entry_diagnostics(hass, entry):
    runtime = entry.runtime_data
    problem = runtime.problem
    stream = runtime.streams
    return {"mode": "Read-only", "state": runtime.status,
            "successful_reads": runtime.updates,
            "push_routes": len(stream.tasks),
            "push_states": sorted(stream.state.values()),
            "push_gaps_since_setup": stream.gaps,
            "push_changes": stream.changes,
            "push_rejected_rows": stream.rejected,
            "event_history_recovered": False,
            "managers": len(runtime.data.managers), "tags": len(runtime.data.tags),
            "tag_name_fallbacks": sum(t.name_fallback for t in runtime.data.tags.values()),
            "manager_name_fallbacks": sum(m.name_fallback for m in runtime.data.managers.values()),
            "issues": runtime.data.issues, "failure": problem.kind if problem else None,
            "operation": problem.operation if problem else None,
            "http_status": problem.status if problem else None}
