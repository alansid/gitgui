import json
import os
from pathlib import Path
from typing import Any


def get_config_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        cfg_dir = Path(appdata) / "TeamGitGUI"
    else:
        cfg_dir = Path.home() / ".teamgitgui"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir / "config.json"


class ConfigStore:
    def __init__(self) -> None:
        self.path = get_config_path()
        self.data: dict[str, Any] = {
            "recent_repos": [],
            "last_repo": "",
            "last_shared_dir": "",
            "default_main_branch": "main",
            "theme": "dark",
        }
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            with self.path.open("r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except Exception:
            pass

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def add_recent_repo(self, repo_path: str) -> None:
        norm = os.path.normpath(repo_path)
        recents = [r for r in self.data.get("recent_repos", []) if os.path.normcase(r) != os.path.normcase(norm)]
        recents.insert(0, norm)
        self.data["recent_repos"] = recents[:12]
        self.data["last_repo"] = norm
        self.save()

    def remove_recent_repo(self, repo_path: str) -> None:
        norm = os.path.normpath(repo_path)
        recents = [r for r in self.data.get("recent_repos", []) if os.path.normcase(r) != os.path.normcase(norm)]
        self.data["recent_repos"] = recents
        if os.path.normcase(self.data.get("last_repo", "")) == os.path.normcase(norm):
            self.data["last_repo"] = recents[0] if recents else ""
        self.save()

    def get_recent_repos(self) -> list[str]:
        return [r for r in self.data.get("recent_repos", []) if r]

    def get_last_repo(self) -> str:
        return self.data.get("last_repo", "")

    def set_last_shared_dir(self, shared_path: str) -> None:
        self.data["last_shared_dir"] = shared_path
        self.save()

    def get_last_shared_dir(self) -> str:
        return self.data.get("last_shared_dir", "")

    def get_theme(self) -> str:
        val = self.data.get("theme", "dark")
        return val if val in ("dark", "light") else "dark"

    def set_theme(self, theme: str) -> None:
        if theme in ("dark", "light"):
            self.data["theme"] = theme
            self.save()
