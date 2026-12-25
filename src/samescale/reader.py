"""Transient navigation built only from the validated P1 projection."""

from harnesslab.traces.contracts import Data


def reader_view(envelope: Data) -> Data:
    report = envelope["report"]
    if report["order"] != "source":
        return envelope

    # An observation may reference a check or retry not otherwise distinguishable
    # from an ordinary successful command. Keep every such link in source order.
    referenced = {
        line
        for observation in report["observations"]
        for line in [*observation["refs"], observation.get("intervening_edit")]
        if line is not None
    }
    key_lines = []
    for event in report["events"]:
        kind, state = event["kind"], event["state"]
        if (
            event["line"] in referenced
            or event.get("claim")
            or kind in {"stop", "gap"}
            or state in {"failed", "zero", "conflict"}
            or (state == "started" and not event.get("pair"))
            or (
                state not in {"started", "updated"}
                and (kind == "edit" or (kind == "command" and event.get("action") == "test"))
            )
        ):
            key_lines.append(event["line"])
    return {**envelope, "keyLines": key_lines}
