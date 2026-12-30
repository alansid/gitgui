from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

import webview
from webview.dom import DOMEventHandler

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
        def _apply() -> None:
            for delay in (0.05, 0.25, 0.6):
                time.sleep(delay)
                api.sync_titlebar_theme()

        threading.Thread(target=_apply, daemon=True).start()

    def _on_loaded() -> None:
        """Bind native OS folder/file drag-and-drop via PyWebView DOMEventHandler."""
        def _on_drop(e: dict) -> None:
            files = (e.get("dataTransfer") or {}).get("files") or []
            for f in files:
                full_path = f.get("pywebviewFullPath") or ""
                if not full_path:
                    continue
                target = full_path if os.path.isdir(full_path) else os.path.dirname(full_path)
                if target:
                    payload = json.dumps(target, ensure_ascii=False)
                    window.evaluate_js(
                        f"window.__teamgitHandleDroppedFolder && window.__teamgitHandleDroppedFolder({payload})"
                    )
                    break

        try:
            doc = window.dom.document
            doc.events.dragenter += DOMEventHandler(lambda e: None, True, False)
            doc.events.dragover += DOMEventHandler(lambda e: None, True, False)
            doc.events.drop += DOMEventHandler(_on_drop, True, False)
        except Exception:
            pass

    window.events.shown += _on_shown
    window.events.loaded += _on_loaded

    start_kwargs: dict = {"gui": "edgechromium"}
    if icon_path.exists():
        start_kwargs["icon"] = str(icon_path)

    webview.start(**start_kwargs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
