from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from config_store import ConfigStore
from git_service import FileChange, GitResult, GitService, normalize_git_path


def _set_win32_dark_titlebar(window_title: str, dark: bool) -> None:
    """Apply native Windows 10/11 dark/light titlebar to the PyWebView window."""
    if sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, window_title)
        if not hwnd:
            return
        value = ctypes.c_int(1 if dark else 0)
        dwmapi = ctypes.windll.dwmapi
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


def _result_to_dict(res: GitResult, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "ok": res.ok,
        "command": res.command,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "returncode": res.returncode,
        "hint": res.hint,
        "combined_output": res.combined_output,
        "is_dubious_ownership": "dubious ownership" in (res.stderr or "").lower(),
    }
    if extra:
        data.update(extra)
    return data


def _serialize_change(c: FileChange, scope: str) -> dict[str, Any]:
    label = c.status_label
    if scope == "staged":
        st_map = {"A": "新增", "M": "修改", "D": "刪除", "R": "改名", "C": "複製"}
        label = st_map.get(c.index_status, c.status_label)
    elif scope == "unstaged" and not c.is_untracked:
        st_map = {"M": "修改", "D": "刪除", "R": "改名"}
        label = st_map.get(c.worktree_status, c.status_label)

    return {
        "path": c.path,
        "name": Path(c.path).name,
        "dir": "" if str(Path(c.path).parent) == "." else str(Path(c.path).parent).replace("\\", "/"),
        "orig_path": c.orig_path,
        "status_label": label,
        "status_code": c.status_code,
        "scope": scope,
        "is_conflicted": c.is_conflicted,
        "is_untracked": c.is_untracked,
        "is_deleted": c.is_deleted,
    }


def _count_diff_delta(diff_text: str) -> tuple[int, int]:
    adds = 0
    dels = 0
    for line in (diff_text or "").splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            adds += 1
        elif line.startswith("-") and not line.startswith("---"):
            dels += 1
    return adds, dels


class TeamGitApi:
    """Python backend API exposed to Modern Web UI via PyWebView JS bridge."""

    def __init__(self) -> None:
        self.config = ConfigStore()
        self._logs: list[str] = []
        self._log_lock = threading.Lock()
        self.git = GitService(log_callback=self._append_log)
        self._window: Any = None
        self.window_title = "TeamGit — 團隊共用資料夾 Git 工具"

    def attach_window(self, window: Any) -> None:
        self._window = window

    def _append_log(self, text: str) -> None:
        with self._log_lock:
            self._logs.append(text)
            if len(self._logs) > 400:
                self._logs = self._logs[-400:]

    def get_logs(self) -> list[str]:
        with self._log_lock:
            return list(self._logs)

    def clear_logs(self) -> dict[str, Any]:
        with self._log_lock:
            self._logs.clear()
        return {"ok": True}

    def sync_titlebar_theme(self) -> None:
        _set_win32_dark_titlebar(self.window_title, dark=(self.config.get_theme() == "dark"))

    def set_theme(self, theme: str) -> dict[str, Any]:
        val = "light" if theme == "light" else "dark"
        self.config.set_theme(val)
        _set_win32_dark_titlebar(self.window_title, dark=(val == "dark"))
        return {"ok": True, "theme": val}

    def get_initial_state(self) -> dict[str, Any]:
        ok, ver = self.git.check_git_installed()
        last = self.config.get_last_repo()
        valid_last = ""
        if last and self.git.is_git_repo(last):
            valid_last = self.git.get_repo_root(last)
        return {
            "git_installed": ok,
            "git_version": ver,
            "theme": self.config.get_theme(),
            "recent_repos": [{"path": r, "name": Path(r).name} for r in self.config.get_recent_repos()],
            "current_repo": valid_last,
            "last_shared_dir": self.config.get_last_shared_dir(),
            "logs": self.get_logs(),
        }

    def pick_folder(self, initial_dir: str = "", append_repo_git_from: str = "") -> dict[str, Any]:
        if not self._window:
            return {"ok": False, "path": ""}
        try:
            import webview

            start = initial_dir if (initial_dir and os.path.isdir(initial_dir)) else str(Path.home())
            dlg_type = getattr(webview, "FileDialog", None)
            folder_const = dlg_type.FOLDER if dlg_type is not None else webview.FOLDER_DIALOG
            result = self._window.create_file_dialog(folder_const, directory=start)
            if not result:
                return {"ok": False, "path": ""}
            chosen = result[0] if isinstance(result, (list, tuple)) else str(result)
            if append_repo_git_from:
                src_name = Path(append_repo_git_from.strip() or "project").name
                if not src_name.endswith(".git"):
                    src_name += ".git"
                chosen = os.path.join(chosen, src_name)
            return {"ok": True, "path": chosen}
        except Exception as exc:
            return {"ok": False, "path": "", "error": str(exc)}

    def open_repo(self, repo_path: str) -> dict[str, Any]:
        cleaned = (repo_path or "").strip()
        if not cleaned or not os.path.isdir(cleaned):
            return {"ok": False, "error": f"路徑不存在：{cleaned}"}

        if not self.git.is_git_repo(cleaned):
            probe = self.git.run(["status"], cwd=cleaned, quiet=True)
            if "dubious ownership" in probe.stderr.lower():
                return {
                    "ok": False,
                    "is_dubious_ownership": True,
                    "stderr": probe.stderr,
                    "error": "偵測到 Windows 權限限制 (dubious ownership)，是否立即自動加入 Git 信任名單並開啟？",
                }
            return {
                "ok": False,
                "error": f"此資料夾不是 Git 專案：\n{cleaned}\n\n若要從共用資料夾下載專案，請使用「連線與權限精靈」。",
            }

        root = self.git.get_repo_root(cleaned)
        self.config.add_recent_repo(root)
        return {
            "ok": True,
            "repo_path": root,
            "recent_repos": [{"path": r, "name": Path(r).name} for r in self.config.get_recent_repos()],
        }

    def remove_recent_repo(self, repo_path: str) -> dict[str, Any]:
        self.config.remove_recent_repo(repo_path)
        return {
            "ok": True,
            "recent_repos": [{"path": r, "name": Path(r).name} for r in self.config.get_recent_repos()],
        }

    def get_repo_snapshot(
        self,
        repo_path: str,
        log_limit: int = 100,
        log_scope: str = "all",
        log_search: str = "",
        log_author: str = "",
    ) -> dict[str, Any]:
        if not repo_path or not self.git.is_git_repo(repo_path):
            return {"ok": False, "error": "無效的 Git 專案路徑"}

        st = self.git.get_status(repo_path)
        local_b, remote_b = self.git.get_branches(repo_path)
        graph_commits = self.git.get_log_graph(
            repo_path,
            limit=int(log_limit or 100),
            scope=log_scope or "all",
            search=log_search or "",
            author=log_author or "",
        )
        stashes = self.git.get_stashes(repo_path)
        tags = self.git.get_tags(repo_path)
        user_name, user_email = self.git.get_user_identity(repo_path)

        return {
            "ok": True,
            "status": {
                "repo_path": st.repo_path,
                "repo_name": Path(st.repo_path).name,
                "branch": st.branch,
                "detached": st.detached,
                "upstream": st.upstream,
                "ahead": st.ahead,
                "behind": st.behind,
                "is_merging": st.is_merging,
                "is_rebasing": st.is_rebasing,
                "conflicted_count": len(st.conflicted_files),
                "remotes": st.remotes,
                "conflicted": [_serialize_change(c, "conflicted") for c in st.conflicted_files],
                "staged": [_serialize_change(c, "staged") for c in st.staged_files],
                "unstaged": [_serialize_change(c, "unstaged") for c in st.unstaged_files],
                "total_changes": len(st.changes),
            },
            "local_branches": [
                {
                    "name": b.name,
                    "is_current": b.is_current,
                    "upstream": b.upstream,
                    "commit_hash": b.commit_hash,
                    "subject": b.subject,
                }
                for b in local_b
            ],
            "remote_branches": [
                {
                    "name": b.name,
                    "commit_hash": b.commit_hash,
                    "subject": b.subject,
                }
                for b in remote_b
            ],
            "commits": [
                {
                    "full_hash": c.full_hash,
                    "short_hash": c.short_hash,
                    "parents": c.parents,
                    "refs": c.refs,
                    "subject": c.subject,
                    "author": c.author,
                    "short_date": c.short_date,
                    "rel_date": c.rel_date,
                }
                for c in graph_commits
            ],
            "stashes": [{"ref": s.ref, "message": s.message, "rel_date": s.rel_date} for s in stashes],
            "tags": [
                {"name": t.name, "commit_hash": t.commit_hash, "date": t.date, "subject": t.subject}
                for t in tags
            ],
            "identity": {"name": user_name, "email": user_email},
            "recent_repos": [{"path": r, "name": Path(r).name} for r in self.config.get_recent_repos()],
            "logs": self.get_logs(),
        }

    # --- Diff & Staging (Staged / Unstaged / Amend / Conflicts / .gitignore) ---
    def get_file_diff(
        self,
        repo_path: str,
        file_path: str,
        scope: str = "unstaged",
        is_untracked: bool = False,
    ) -> dict[str, Any]:
        ch = FileChange(
            path=file_path,
            index_status="?" if is_untracked else "M",
            worktree_status="?" if is_untracked else "M",
        )
        diff_text = self.git.get_file_diff(repo_path, ch, scope=scope or "all")
        adds, dels = _count_diff_delta(diff_text)
        return {"ok": True, "diff": diff_text, "adds": adds, "dels": dels}

    def stage_file(self, repo_path: str, file_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.stage_file(repo_path, file_path), {"logs": self.get_logs()})

    def unstage_file(self, repo_path: str, file_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.unstage_file(repo_path, file_path), {"logs": self.get_logs()})

    def stage_all(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.stage_all(repo_path), {"logs": self.get_logs()})

    def unstage_all(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.unstage_all(repo_path), {"logs": self.get_logs()})

    def get_last_commit_message(self, repo_path: str) -> dict[str, Any]:
        return {"ok": True, "message": self.git.get_last_commit_message(repo_path)}

    def commit_staged(
        self,
        repo_path: str,
        message: str,
        amend: bool = False,
        push_after: bool = False,
        auto_stage_all: bool = False,
    ) -> dict[str, Any]:
        if auto_stage_all:
            r_add = self.git.stage_all(repo_path)
            if not r_add.ok:
                return _result_to_dict(r_add, {"logs": self.get_logs()})
        res = self.git.commit_staged(
            repo_path,
            message=message or "",
            amend=bool(amend),
            push_after=bool(push_after),
            remote="origin",
        )
        return _result_to_dict(res, {"logs": self.get_logs()})

    def discard_file(self, repo_path: str, file_path: str, is_untracked: bool = False) -> dict[str, Any]:
        ch = FileChange(
            path=file_path,
            index_status="?" if is_untracked else "M",
            worktree_status="?" if is_untracked else "M",
        )
        return _result_to_dict(self.git.discard_file(repo_path, ch), {"logs": self.get_logs()})

    def resolve_conflict(self, repo_path: str, file_path: str, strategy: str) -> dict[str, Any]:
        return _result_to_dict(self.git.resolve_conflict(repo_path, file_path, strategy), {"logs": self.get_logs()})

    def add_to_gitignore(self, repo_path: str, pattern: str) -> dict[str, Any]:
        return _result_to_dict(self.git.add_to_gitignore(repo_path, pattern), {"logs": self.get_logs()})

    def abort_merge(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.abort_merge(repo_path), {"logs": self.get_logs()})

    # --- Commit History & Commit Actions ---
    def get_commit_details(self, repo_path: str, commit_hash: str) -> dict[str, Any]:
        details = self.git.get_commit_details(repo_path, commit_hash)
        files = self.git.get_commit_files(repo_path, commit_hash)
        return {"ok": True, "details": details, "files": files}

    def get_commit_file_diff(self, repo_path: str, commit_hash: str, file_path: str) -> dict[str, Any]:
        diff_text = self.git.get_commit_file_diff(repo_path, commit_hash, file_path)
        adds, dels = _count_diff_delta(diff_text)
        return {"ok": True, "diff": diff_text, "adds": adds, "dels": dels}

    def cherry_pick(self, repo_path: str, commit_hash: str) -> dict[str, Any]:
        return _result_to_dict(self.git.cherry_pick(repo_path, commit_hash), {"logs": self.get_logs()})

    def revert_commit(self, repo_path: str, commit_hash: str) -> dict[str, Any]:
        return _result_to_dict(self.git.revert_commit(repo_path, commit_hash), {"logs": self.get_logs()})

    def reset_to_commit(self, repo_path: str, commit_hash: str, mode: str = "mixed") -> dict[str, Any]:
        return _result_to_dict(self.git.reset_to_commit(repo_path, commit_hash, mode), {"logs": self.get_logs()})

    def checkout_commit(self, repo_path: str, commit_hash: str) -> dict[str, Any]:
        return _result_to_dict(self.git.checkout_commit(repo_path, commit_hash), {"logs": self.get_logs()})

    # --- Core Sync ---
    def pull(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.pull(repo_path, remote="origin"), {"logs": self.get_logs()})

    def push(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.push(repo_path, remote="origin"), {"logs": self.get_logs()})

    def fetch(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.fetch(repo_path, remote="origin"), {"logs": self.get_logs()})

    # --- Branches, Checkout, Rebase, Rename ---
    def checkout_branch(self, repo_path: str, branch_name: str, is_remote: bool = False) -> dict[str, Any]:
        return _result_to_dict(
            self.git.checkout_branch(repo_path, branch_name, is_remote=bool(is_remote)),
            {"logs": self.get_logs()},
        )

    def create_branch(
        self,
        repo_path: str,
        new_branch: str,
        base_branch: str = "",
        checkout: bool = True,
    ) -> dict[str, Any]:
        clean = (new_branch or "").strip().replace(" ", "-")
        return _result_to_dict(
            self.git.create_branch(repo_path, clean, base_branch=(base_branch or None), checkout=bool(checkout)),
            {"logs": self.get_logs()},
        )

    def rename_branch(self, repo_path: str, old_name: str, new_name: str) -> dict[str, Any]:
        return _result_to_dict(self.git.rename_branch(repo_path, old_name, new_name), {"logs": self.get_logs()})

    def delete_branch(self, repo_path: str, branch_name: str, force: bool = False) -> dict[str, Any]:
        res = self.git.delete_branch(repo_path, branch_name, force=bool(force))
        return _result_to_dict(
            res,
            {
                "not_fully_merged": "not fully merged" in (res.stderr or "").lower(),
                "logs": self.get_logs(),
            },
        )

    def delete_remote_branch(self, repo_path: str, remote_branch_name: str) -> dict[str, Any]:
        return _result_to_dict(
            self.git.delete_remote_branch(repo_path, remote_branch_name),
            {"logs": self.get_logs()},
        )

    def merge_branch(self, repo_path: str, source_branch: str) -> dict[str, Any]:
        return _result_to_dict(self.git.merge_branch(repo_path, source_branch), {"logs": self.get_logs()})

    def merge_into_target(
        self,
        repo_path: str,
        source_branch: str,
        target_branch: str,
        pull_first: bool = True,
        push_after: bool = True,
    ) -> dict[str, Any]:
        return _result_to_dict(
            self.git.merge_into_target(
                repo_path,
                source_branch=source_branch,
                target_branch=target_branch,
                pull_first=bool(pull_first),
                push_after=bool(push_after),
                remote="origin",
            ),
            {"logs": self.get_logs()},
        )

    def rebase_branch(self, repo_path: str, onto_branch: str) -> dict[str, Any]:
        return _result_to_dict(self.git.rebase_branch(repo_path, onto_branch), {"logs": self.get_logs()})

    def rebase_abort(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.rebase_abort(repo_path), {"logs": self.get_logs()})

    def rebase_continue(self, repo_path: str) -> dict[str, Any]:
        return _result_to_dict(self.git.rebase_continue(repo_path), {"logs": self.get_logs()})

    # --- Full Stash List ---
    def stash_push(self, repo_path: str, message: str = "", include_untracked: bool = True) -> dict[str, Any]:
        return _result_to_dict(
            self.git.stash_push_ex(repo_path, message=message or "", include_untracked=bool(include_untracked)),
            {"logs": self.get_logs()},
        )

    def get_stash_diff(self, repo_path: str, stash_ref: str) -> dict[str, Any]:
        diff_text = self.git.get_stash_diff(repo_path, stash_ref)
        adds, dels = _count_diff_delta(diff_text)
        return {"ok": True, "diff": diff_text, "adds": adds, "dels": dels}

    def stash_apply(self, repo_path: str, stash_ref: str) -> dict[str, Any]:
        return _result_to_dict(self.git.stash_apply(repo_path, stash_ref), {"logs": self.get_logs()})

    def stash_pop(self, repo_path: str, stash_ref: str = "") -> dict[str, Any]:
        return _result_to_dict(self.git.stash_pop_ref(repo_path, stash_ref), {"logs": self.get_logs()})

    def stash_drop(self, repo_path: str, stash_ref: str) -> dict[str, Any]:
        return _result_to_dict(self.git.stash_drop(repo_path, stash_ref), {"logs": self.get_logs()})

    # --- Tags ---
    def create_tag(self, repo_path: str, tag_name: str, target: str = "HEAD", message: str = "") -> dict[str, Any]:
        return _result_to_dict(
            self.git.create_tag(repo_path, tag_name, target=target or "HEAD", message=message or ""),
            {"logs": self.get_logs()},
        )

    def delete_tag(self, repo_path: str, tag_name: str) -> dict[str, Any]:
        return _result_to_dict(self.git.delete_tag(repo_path, tag_name), {"logs": self.get_logs()})

    def push_tags(self, repo_path: str, remote: str = "origin") -> dict[str, Any]:
        return _result_to_dict(self.git.push_tags(repo_path, remote=remote or "origin"), {"logs": self.get_logs()})

    # --- Setup Wizard ---
    def create_bare_shared_repo(
        self,
        local_repo_path: str,
        shared_target_path: str,
        reconfigure_local: bool = True,
    ) -> dict[str, Any]:
        if shared_target_path:
            self.config.set_last_shared_dir(shared_target_path)
        res = self.git.create_bare_shared_repo(
            local_repo_path=local_repo_path,
            shared_target_path=shared_target_path,
            reconfigure_local=bool(reconfigure_local),
        )
        if res.ok:
            self.config.add_recent_repo(self.git.get_repo_root(local_repo_path))
        return _result_to_dict(res, {"repo_to_open": local_repo_path if res.ok else "", "logs": self.get_logs()})

    def clone_shared_repo(self, shared_path: str, local_dest_path: str) -> dict[str, Any]:
        if shared_path:
            self.config.set_last_shared_dir(shared_path)
        res = self.git.clone_shared_repo(shared_path, local_dest_path)
        if res.ok:
            self.config.add_recent_repo(self.git.get_repo_root(local_dest_path))
        return _result_to_dict(res, {"repo_to_open": local_dest_path if res.ok else "", "logs": self.get_logs()})

    def connect_existing_to_shared(self, local_repo_path: str, shared_path: str) -> dict[str, Any]:
        if shared_path:
            self.config.set_last_shared_dir(shared_path)
        res = self.git.connect_existing_to_shared(local_repo_path, shared_path)
        if res.ok:
            self.config.add_recent_repo(self.git.get_repo_root(local_repo_path))
        return _result_to_dict(res, {"repo_to_open": local_repo_path if res.ok else "", "logs": self.get_logs()})

    def add_safe_directory(self, path_str: str) -> dict[str, Any]:
        return _result_to_dict(self.git.add_safe_directory(path_str), {"logs": self.get_logs()})

    def add_safe_directory_wildcard(self) -> dict[str, Any]:
        return _result_to_dict(
            self.git.run(["config", "--global", "--add", "safe.directory", "*"]),
            {"logs": self.get_logs()},
        )

    def auto_fix_dubious_ownership(self, error_text: str, fallback_path: str = "") -> dict[str, Any]:
        return _result_to_dict(
            self.git.auto_fix_dubious_ownership(error_text, fallback_path),
            {"logs": self.get_logs()},
        )

    def get_user_identity(self, repo_path: str = "") -> dict[str, Any]:
        name, email = self.git.get_user_identity(repo_path or None)
        return {"ok": True, "name": name, "email": email}

    def set_user_identity(self, name: str, email: str) -> dict[str, Any]:
        return _result_to_dict(self.git.set_user_identity(name, email, global_scope=True), {"logs": self.get_logs()})

    # --- Azure Sync ---
    def set_remote_url(self, repo_path: str, remote_name: str, url: str) -> dict[str, Any]:
        return _result_to_dict(self.git.set_remote_url(repo_path, remote_name, url), {"logs": self.get_logs()})

    def sync_to_azure(self, repo_path: str, branch: str, azure_url: str = "") -> dict[str, Any]:
        if azure_url.strip():
            self.git.set_remote_url(repo_path, "azure", azure_url.strip())
        return _result_to_dict(self.git.sync_to_azure(repo_path, branch=branch), {"logs": self.get_logs()})

    def sync_from_azure(self, repo_path: str, branch: str, azure_url: str = "") -> dict[str, Any]:
        if azure_url.strip():
            self.git.set_remote_url(repo_path, "azure", azure_url.strip())
        return _result_to_dict(self.git.sync_from_azure(repo_path, branch=branch), {"logs": self.get_logs()})

    # --- OS Developer Quick Tools ---
    def open_file_in_editor(self, repo_path: str, rel_path: str) -> dict[str, Any]:
        full_path = os.path.join(repo_path, rel_path)
        if not os.path.exists(full_path):
            return {"ok": False, "error": f"檔案不存在或已刪除：{full_path}"}
        code_exe = shutil.which("code")
        try:
            if code_exe:
                subprocess.Popen([code_exe, full_path], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                os.startfile(full_path)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def reveal_in_explorer(self, repo_path: str, rel_path: str = "") -> dict[str, Any]:
        try:
            full_path = os.path.normpath(os.path.join(repo_path, rel_path)) if rel_path else os.path.normpath(repo_path)
            if rel_path and os.path.exists(full_path):
                subprocess.Popen(["explorer", "/select,", full_path])
            else:
                subprocess.Popen(["explorer", os.path.normpath(repo_path)])
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_terminal(self, repo_path: str) -> dict[str, Any]:
        target = os.path.normpath(repo_path) if repo_path and os.path.isdir(repo_path) else str(Path.home())
        try:
            wt = shutil.which("wt")
            if wt:
                subprocess.Popen([wt, "-d", target])
            else:
                subprocess.Popen(
                    ["powershell", "-NoExit", "-Command", f"Set-Location -LiteralPath '{target}'"],
                    creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                )
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def normalize_path(self, raw_path: str) -> str:
        return normalize_git_path(raw_path)
