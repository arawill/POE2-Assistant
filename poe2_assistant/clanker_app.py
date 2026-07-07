"""Runtime assembly for the Clanker command."""

from __future__ import annotations

from typing import Any

from .ai.conversation_service import ConversationService
from .ai.provider import create_provider
from .ai.tools import ClankerTools
from .assistant_live import AssistantLive
from .core.event_bus import EventBus
from .core.game_state import GameStateStore
from .core.logging_config import configure_logging
from .core.memory import ClankerMemory
from .core.settings import SettingsStore
from .item_scanner import ItemScanner
from .mod_database import ModDatabase
from .screen_capture import ScreenRegion


def run_clanker(
    overlay: bool = True,
    voice: bool | None = None,
    mock_ai: bool = False,
    monitor: int = 1,
    region: ScreenRegion | None = None,
    debug: bool = False,
) -> int:
    configure_logging(debug=debug)
    settings_store = SettingsStore()
    settings = settings_store.load()
    settings["overlay"]["monitor"] = monitor
    if voice is not None:
        settings["voice"]["enabled"] = bool(voice)

    event_bus = EventBus()
    game_state = GameStateStore()
    memory_enabled = not bool(settings.get("privacy", {}).get("store_audio", False))
    ClankerMemory(enabled=memory_enabled)
    mod_database = ModDatabase.load("data/mods")
    item_scanner = ItemScanner(mods_dir="data/mods", base_types_path="data/items/base_types.json")
    tools = ClankerTools(game_state, mod_database, settings, event_bus=event_bus)
    provider = create_provider(settings, mock=mock_ai)
    conversation = ConversationService(
        provider=provider,
        tools=tools,
        game_state=game_state,
        event_bus=event_bus,
        personality=str(settings.get("personality", "concise")),
    )

    game_state.set_assistant_status("starting")
    if not provider.configured:
        event_bus.publish(
            "overlay_notification",
            {"title": "Clanker", "message": "IA no configurada"},
        )

    assistant = _build_assistant(
        monitor=monitor,
        region=region,
        event_bus=event_bus,
        game_state=game_state,
        debug=debug,
        console_output=not overlay,
    )

    if not overlay:
        if assistant is None:
            print("Clanker iniciado sin overlay, pero los sensores no pudieron arrancar.")
            return 1
        assistant.run_console()
        return 0

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise RuntimeError(
            "Falta PySide6. Ejecuta: python -m pip install -r requirements.txt"
        ) from exc

    from .overlay.overlay_controller import OverlayController
    from .overlay.overlay_window import OverlayWindow

    app = QApplication.instance() or QApplication([])
    overlay_settings = settings.get("overlay", {}) if isinstance(settings, dict) else {}
    window = OverlayWindow(
        locked=bool(overlay_settings.get("locked", True)),
        opacity=float(overlay_settings.get("opacity", 0.9)),
        scale=float(overlay_settings.get("scale", 1.0)),
        exclude_from_capture=bool(overlay_settings.get("exclude_from_capture", True)),
    )
    controller = OverlayController(
        app=app,
        window=window,
        game_state=game_state,
        event_bus=event_bus,
        conversation=conversation,
        item_scanner=item_scanner,
        settings=settings,
        assistant=assistant,
        settings_store=settings_store,
    )
    try:
        return controller.start()
    finally:
        controller.stop()


def _build_assistant(
    monitor: int,
    region: ScreenRegion | None,
    event_bus: EventBus,
    game_state: GameStateStore,
    debug: bool,
    console_output: bool,
) -> AssistantLive | None:
    try:
        return AssistantLive(
            monitor=monitor,
            region=region,
            interval=0.25,
            currency_scan_interval=1.5,
            zones_config="data/zones.json",
            context_template_dir="data/context_templates",
            inventory_output="inventory_report.json",
            item_output="item_report.json",
            disable_item_watch=True,
            ocr_profile="fast",
            change_threshold=8.0,
            debug=debug,
            event_bus=event_bus,
            game_state=game_state,
            console_output=console_output,
        )
    except Exception as exc:
        game_state.add_error(str(exc), {"component": "assistant_live"})
        event_bus.publish("error", {"message": str(exc), "component": "assistant_live"})
        return None
