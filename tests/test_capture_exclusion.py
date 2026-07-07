from __future__ import annotations

from poe2_assistant.overlay import capture_exclusion


class FakeWidget:
    def winId(self) -> int:
        return 123


class FakeUser32:
    def __init__(self) -> None:
        self.calls = []

    def SetWindowDisplayAffinity(self, hwnd: int, affinity: int) -> bool:
        self.calls.append((hwnd, affinity))
        return True


class FakeWindll:
    def __init__(self) -> None:
        self.user32 = FakeUser32()


def test_capture_exclusion_sets_private_and_broadcast_modes(monkeypatch) -> None:
    fake = FakeWindll()
    monkeypatch.setattr(capture_exclusion.platform, "system", lambda: "Windows")
    monkeypatch.setattr(capture_exclusion.ctypes, "windll", fake, raising=False)

    enabled = capture_exclusion.set_excluded_from_capture(FakeWidget(), True)
    disabled = capture_exclusion.set_excluded_from_capture(FakeWidget(), False)

    assert enabled is True
    assert disabled is True
    assert fake.user32.calls == [
        (123, capture_exclusion.WDA_EXCLUDEFROMCAPTURE),
        (123, capture_exclusion.WDA_NONE),
    ]
