"""Deprecated legacy CLI entry point.

The former implementation exposed raw server payloads and multiple unsigned
network paths. It is intentionally disabled; use the bounded daily-cycle
workflow or read-only credential verification instead.
"""

if __name__ == "__main__":
    raise SystemExit("legacy CLI disabled; use the approved flop-daily workflow")
