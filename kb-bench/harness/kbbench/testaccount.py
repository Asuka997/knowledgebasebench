"""Credentials for the throwaway accounts the benchmark creates.

Every platform under test is a disposable instance that exists for the length of
one run and is then destroyed, so these are not secrets in any meaningful sense.
They are kept out of the adapters anyway, for two reasons: a hardcoded password
in a public repository trips secret scanners and teaches the wrong habit, and
anyone re-running the benchmark on a reachable host should be able to change
them without editing source.
"""

from __future__ import annotations

import os

#: Overridable so a run on a host that is not fully isolated can use something
#: of its own. The default is fine for a laptop or a disposable VM.
EMAIL = os.environ.get("KBBENCH_ACCOUNT_EMAIL", "bench@kbbench.local")
PASSWORD = os.environ.get("KBBENCH_ACCOUNT_PASSWORD", "kbbench-throwaway-pw")
DISPLAY_NAME = os.environ.get("KBBENCH_ACCOUNT_NAME", "kbbench")
