from __future__ import annotations

import os

from poe2_assistant.runtime_flags import configure_runtime_flags


def test_paddle_onednn_flags_are_set_before_imports() -> None:
    configure_runtime_flags()
    assert os.environ.get("FLAGS_use_mkldnn") == "0"
    assert os.environ.get("FLAGS_use_onednn") == "0"
    assert os.environ.get("FLAGS_tracer_onednn_ops_on") == ""
