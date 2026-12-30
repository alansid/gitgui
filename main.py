from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import webview

from api_bridge import TeamGitApi


def get_base_dir() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def main() -> int:
    api = TeamGitApi()
    base_dir = get_base_dir()
    index_html = base_dir / "web" / "index.html"
    icon_path = base_dir / "assets" / "app_icon.ico"

    is_dark = api.config.get_theme() == "dark"
    bg_color = "#09090b" if is_dark else "#f8f9fb"

    window = webview.create_window(
        title=api.window_title,
        url=index_html.as_uri(),
        js_api=api,
        width=1360,
        height=860,
        min_size=(1020, 680),
        background_color=bg_color,
    )
    api.attach_window(window)

    def _on_shown() -> None:
        # Sync Windows 10/11 native dark/light titlebar once HWND is ready
        def _apply() -> None:
            for delay in (0.05, 0.25, 0.6):
                time.sleep(delay)
                api.sync_titlebar_theme()

        threading.Thread(target=_apply, daemon=True).start()

    window.events.shown += _on_shown

    start_kwargs: dict = {"gui": "edgechromium"}
    if icon_path.exists():
        start_kwargs["icon"] = str(icon_path)

    webview.start(**start_kwargs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
