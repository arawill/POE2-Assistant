"""Process-wide runtime flags for third-party libraries.

Python imports this module automatically during interpreter startup when the
project root is on ``sys.path``. Keep this file tiny and side-effect free apart
from environment flags that must be set before optional native libraries load.
"""

from __future__ import annotations

from poe2_assistant.runtime_flags import configure_runtime_flags


configure_runtime_flags()
