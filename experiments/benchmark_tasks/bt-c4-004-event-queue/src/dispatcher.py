"""Dispatcher — routes events to handlers by kind."""


class Dispatcher:
    def dispatch(self, event: dict) -> str:
        """Route event and return a formatted response string.

        BUG: checks event.get('type') but the field is named 'kind'.
        """
        kind = event.get("type")  # BUG: should be event.get("kind")
        msg = event.get("msg", "")
        if kind == "alert":
            return f"ALERT: {msg}"
        return f"INFO: {msg}"
