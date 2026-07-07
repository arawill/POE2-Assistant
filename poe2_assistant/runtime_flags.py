"""Runtime flags that must be set before optional native libraries load."""

from __future__ import annotations

import os
from pathlib import Path


def configure_runtime_flags() -> None:
    """Disable unstable Paddle oneDNN/MKLDNN kernels on Windows."""

    cache_dir = Path.cwd() / "data" / "cache"
    try:
        (cache_dir / "matplotlib").mkdir(parents=True, exist_ok=True)
        (cache_dir / "paddlex").mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    os.environ.setdefault("FLAGS_use_mkldnn", "0")
    os.environ.setdefault("FLAGS_use_onednn", "0")
    os.environ.setdefault("FLAGS_tracer_onednn_ops_on", "")
    os.environ.setdefault("MPLCONFIGDIR", str(cache_dir / "matplotlib"))
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(cache_dir / "paddlex"))
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
