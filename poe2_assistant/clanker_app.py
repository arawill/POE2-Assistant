"""Runtime assembly for the Clanker command."""

from __future__ import annotations

import time

from .ai.conversation_service import ConversationService
from .ai.provider import create_provider
from .ai.tools import ClankerTools
from .context_validator import CurrencyTabValidator
from .core.app_state import AppState
from .core.event_bus import EventBus
from .core.logging_config import configure_logging
from .core.settings import SettingsStore
from .game_window import detect_game_monitor
from .inventory_reader import InventoryReader, InventoryScanState
from .item_scanner import ItemScanner
from .mod_database import ModDatabase
from .screen_capture import ScreenCapture, ScreenRegion, list_monitors
from .services.currency_service import CurrencyService
from .services.item_service import ItemService
from .zones_config import is_unified_zones_file


def run_clanker(
    overlay: bool = True,
    voice: bool | None = None,
    mock_ai: bool = False,
    monitor: int | None = None,
    region: ScreenRegion | None = None,
    debug: bool = False,
) -> int:
    configure_logging(debug=debug)
    settings_store = SettingsStore()
    settings = settings_store.load()
    if voice is not None:
        settings["voice"]["enabled"] = bool(voice)

    event_bus = EventBus()
    app_state = AppState()
    selected_monitor = _resolve_monitor(monitor=monitor, region=region, settings=settings)
    settings["overlay"]["monitor"] = selected_monitor
    mod_database = ModDatabase.load("data/mods")
    item_scanner = ItemScanner(mods_dir="data/mods", base_types_path="data/items/base_types.json")
    item_service = ItemService(item_scanner, app_state)
    tools = ClankerTools(app_state, mod_database, settings, event_bus=event_bus)
    provider = create_provider(settings, mock=mock_ai)
    app_state.set_ai_status("mock" if "Mock" in type(provider).__name__ else "online")
    conversation = ConversationService(
        provider=provider,
        tools=tools,
        game_state=app_state,
        event_bus=event_bus,
        personality=str(settings.get("personality", "concise")),
    )

    if not provider.configured:
        event_bus.publish(
            "overlay_notification",
            {"title": "Clanker", "message": "IA no configurada"},
        )

    currency_service = _build_currency_service(
        monitor=selected_monitor,
        region=region,
        state=app_state,
        debug=debug,
    )

    if not overlay:
        if currency_service is None:
            print("Clanker iniciado sin overlay, pero el lector de currencies no pudo arrancar.")
            return 1
        try:
            while True:
                currency_service.scan_once()
                time.sleep(1.5)
        except KeyboardInterrupt:
            print("Clanker detenido.")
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
        app_state=app_state,
        event_bus=event_bus,
        conversation=conversation,
        item_service=item_service,
        settings=settings,
        currency_service=currency_service,
        settings_store=settings_store,
    )
    try:
        return controller.start()
    finally:
        controller.stop()


def _build_currency_service(
    monitor: int,
    region: ScreenRegion | None,
    state: AppState,
    debug: bool,
) -> CurrencyService | None:
    try:
        currency_config = "data/config_zonas.json"
        context_config = "data/context_zones.json"
        zones_config = "data/zones.json"
        if is_unified_zones_file(zones_config):
            currency_config = zones_config
            context_config = zones_config

        capture = ScreenCapture(monitor=monitor, region=region)
        reader = InventoryReader(
            config_path=currency_config,
            debug=debug,
            debug_dir="debug/clanker_currency",
            use_gpu=False,
            ocr_profile="fast",
        )
        context_validator = CurrencyTabValidator(
            context_config=context_config,
            template_dir="data/context_templates",
            threshold=0.80,
            debug=debug,
            debug_dir="debug/assistant_live/context",
        )
        return CurrencyService(
            reader=reader,
            capture=capture,
            state=state,
            context_validator=context_validator,
            output_path="inventory_report.json",
            scan_state=InventoryScanState(),
            change_threshold=8.0,
            verbose=False,
        )
    except Exception as exc:
        state.add_error(str(exc), {"component": "currency_service"})
        return None


def _resolve_monitor(
    *,
    monitor: int | None,
    region: ScreenRegion | None,
    settings: dict[str, object],
) -> int:
    if region is not None:
        if monitor is not None:
            return monitor
        overlay = settings.get("overlay", {}) if isinstance(settings, dict) else {}
        if isinstance(overlay, dict):
            return int(overlay.get("monitor", 1) or 1)
        return 1
    try:
        detection = detect_game_monitor(
            monitor_override=monitor,
            settings=settings,
            monitors=list_monitors(),
        )
        return detection.monitor
    except Exception:
        overlay = settings.get("overlay", {}) if isinstance(settings, dict) else {}
        if isinstance(overlay, dict):
            return int(overlay.get("monitor", 1) or 1)
        return 1
