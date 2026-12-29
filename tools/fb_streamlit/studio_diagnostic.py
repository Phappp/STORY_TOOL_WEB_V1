"""Read-only browser-harness 'look' script. No cookies or account data."""

OUT = {"readyState": js("document.readyState"), "online": js("navigator.onLine")}  # noqa: F821
