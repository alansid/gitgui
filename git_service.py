from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


def normalize_git_path(path_str: str) -> str:
    """Convert Windows path (including UNC \\server\\share\\repo.git) to Git-friendly forward-slash format."""
    cleaned = path_str.strip().strip('"').strip("'")
    if not cleaned:
        return ""
    if re.match(r"^(https?|ssh|git)://", cleaned, re.IGNORECASE) or re.match(r"^[^\\/:]+@[^:]+:", cleaned):
        return cleaned
    return cleaned.replace("\\", "/")


def format_safe_directory_value(path_str: str) -> str:
    """Format a local or UNC path for `git config --global --add safe.directory`."""
    norm = normalize_git_path(path_str).rstrip("/")
    if norm.startswith("//"):
        # Git on Windows expects %(prefix)///server/share/path for UNC safe.directory
        return f"%(prefix)/{norm}"
    return norm


@dataclass
class GitResult:
    ok: bool
    command: str
    stdout: str
    stderr: str
    returncode: int
    hint: str = ""

    @property
    def combined_output(self) -> str:
        parts = []
        if self.stdout.strip():
            parts.append(self.stdout.strip())
        if self.stderr.strip():
            parts.append(self.stderr.strip())
        if self.hint:
            parts.append(f"\n💡 建議處理方式：\n{self.hint}")
        return "\n".join(parts)


@dataclass
class FileChange:
    path: str
    index_status: str
    worktree_status: str
    orig_path: str = ""

    @property
    def is_conflicted(self) -> bool:
        pair = self.index_status + self.worktree_status
        return pair in {"DD", "AU", "UD", "UA", "DU", "AA", "UU"}

    @property
    def is_untracked(self) -> bool:
        return self.index_status == "?" and self.worktree_status == "?"

    @property
    def is_deleted(self) -> bool:
        return self.index_status == "D" or self.worktree_status == "D"

    @property
    def status_label(self) -> str:
        if self.is_conflicted:
            return "衝突"
        if self.is_untracked:
            return "未追蹤"
        if self.index_status == "A":
            return "新增"
        if self.is_deleted:
            return "刪除"
        if self.index_status == "R" or self.worktree_status == "R":
            return "改名"
        return "修改"

    @property
    def status_code(self) -> str:
        return f"{self.index_status}{self.worktree_status}".strip() or "M"


@dataclass
class RepoStatus:
    repo_path: str
    branch: str = ""
    detached: bool = False
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    is_merging: bool = False
    is_rebasing: bool = False
    changes: list[FileChange] = field(default_factory=list)
    remotes: dict[str, str] = field(default_factory=dict)

    @property
    def conflicted_files(self) -> list[FileChange]:
        return [c for c in self.changes if c.is_conflicted]

    @property
    def staged_files(self) -> list[FileChange]:
        return [c for c in self.changes if not c.is_conflicted and c.index_status not in (" ", "?")]

    @property
    def unstaged_files(self) -> list[FileChange]:
        return [c for c in self.changes if not c.is_conflicted and (c.is_untracked or c.worktree_status != " ")]


@dataclass
class StashEntry:
    ref: str
    message: str
    rel_date: str


@dataclass
class TagInfo:
    name: str
    commit_hash: str
    date: str
    subject: str


@dataclass
class GraphCommit:
    full_hash: str
    short_hash: str
    parents: list[str]
    refs: list[dict[str, str]]
    subject: str
    author: str
    short_date: str
    rel_date: str


@dataclass
class BranchInfo:
    name: str
    is_current: bool
    is_remote: bool
    upstream: str = ""
    commit_hash: str = ""
    subject: str = ""


@dataclass
class CommitEntry:
    graph: str
    short_hash: str
    full_hash: str
    refs: str
    subject: str
    author: str
    rel_date: str


def explain_git_error(stderr: str) -> str:
    lower = stderr.lower()
    if "dubious ownership" in lower:
        return (
            "Windows 共用資料夾的擁有者與目前帳號不同，Git 基於安全機制暫時阻擋存取。\n"
            "請點選「連線精靈 → 修復權限與設定」一鍵加入 safe.directory，或直接按提示執行修復。"
        )
    if "conflict" in lower or "merge failed" in lower or "unmerged" in lower:
        return (
            "發生程式碼合併衝突！請在「變更與提交」頁籤找到標示為「衝突」的檔案，\n"
            "打開編輯並保留正確的程式碼後，勾選並提交即可完成合併（或按「取消合併」還原）。"
        )
    if "non-fast-forward" in lower or "fetch first" in lower or "updates were rejected" in lower:
        return (
            "遠端共用資料夾已有同事推送的新進度。\n"
            "請先按上方「拉取 (Pull)」合併最新進度，再重新「推送 (Push)」。"
        )
    if "please commit your changes or stash them" in lower or "would be overwritten" in lower:
        return (
            "目前工作區有尚未提交的修改，會與切換分支或拉取衝突。\n"
            "請先「提交 (Commit)」修改，或到「分支與合併」按「暫存變更 (Stash)」後再重試。"
        )
    if "author identity unknown" in lower or "please tell me who you are" in lower:
        return (
            "這台電腦尚未設定 Git 使用者名稱與 Email。\n"
            "請開啟「連線精靈 → 修復權限與設定」填寫姓名與 Email 後即可正常提交。"
        )
    if "authentication failed" in lower or "could not read username" in lower or "403" in lower:
        return (
            "遠端伺服器驗證失敗或權限不足（例如 Azure DevOps 帳號/PAT 過期或政策封鎖）。\n"
            "請確認目前電腦可存取該遠端位址，或檢查 Windows 認證管理員。"
        )
    if "could not resolve host" in lower or "unable to access" in lower:
        return (
            "無法連線至遠端路徑或伺服器，請確認網路連線、VPN 或區網共用資料夾是否可開啟。"
        )
    if "nothing to commit" in lower:
        return "目前沒有任何需要提交的變更。"
    return ""


class GitService:
    def __init__(self, log_callback: Callable[[str], None] | None = None) -> None:
        self.log_callback = log_callback
        self.git_exe = shutil.which("git") or "git"

    def check_git_installed(self) -> tuple[bool, str]:
        try:
            res = self.run(["--version"])
            if res.ok:
                return True, res.stdout.strip()
            return False, res.stderr.strip() or "找不到 Git 執行檔"
        except Exception as exc:
            return False, str(exc)

    def _emit_log(self, text: str) -> None:
        if self.log_callback:
            self.log_callback(text)

    def run(
        self,
        args: list[str],
        cwd: str | None = None,
        timeout: int = 120,
        quiet: bool = False,
    ) -> GitResult:
        full_args = [self.git_exe, "-c", "core.quotepath=false", *args]
        cmd_display = "git " + " ".join(f'"{a}"' if " " in a else a for a in args)
        if not quiet:
            prefix = f"[{cwd}] " if cwd else ""
            self._emit_log(f"$ {prefix}{cmd_display}")

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["LC_ALL"] = "C.UTF-8"

        try:
            proc = subprocess.run(
                full_args,
                cwd=cwd or None,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                creationflags=creationflags,
                env=env,
            )
            ok = proc.returncode == 0
            hint = "" if ok else explain_git_error(proc.stderr + "\n" + proc.stdout)
            res = GitResult(
                ok=ok,
                command=cmd_display,
                stdout=proc.stdout,
                stderr=proc.stderr,
                returncode=proc.returncode,
                hint=hint,
            )
        except subprocess.TimeoutExpired:
            res = GitResult(
                ok=False,
                command=cmd_display,
                stdout="",
                stderr="指令執行逾時（超過 120 秒），請確認共用資料夾或網路連線是否正常。",
                returncode=-1,
                hint="若遠端需要輸入密碼，請先在終端機登入一次或改用共用資料夾。",
            )
        except FileNotFoundError:
            res = GitResult(
                ok=False,
                command=cmd_display,
                stdout="",
                stderr="找不到 git.exe，請確認電腦已安裝 Git for Windows。",
                returncode=-1,
                hint="請從 https://git-scm.com/download/win 安裝 Git 後重新開啟本程式。",
            )
        except Exception as exc:
            res = GitResult(
                ok=False,
                command=cmd_display,
                stdout="",
                stderr=str(exc),
                returncode=-1,
            )

        if not quiet:
            if res.stdout.strip():
                self._emit_log(res.stdout.rstrip())
            if res.stderr.strip():
                self._emit_log(res.stderr.rstrip())
            if res.hint:
                self._emit_log(f"💡 {res.hint}")
        return res

    def is_git_repo(self, path: str) -> bool:
        if not path or not os.path.isdir(path):
            return False
        res = self.run(["rev-parse", "--is-inside-work-tree"], cwd=path, quiet=True)
        return res.ok and res.stdout.strip().lower() == "true"

    def get_repo_root(self, path: str) -> str:
        res = self.run(["rev-parse", "--show-toplevel"], cwd=path, quiet=True)
        if res.ok and res.stdout.strip():
            return os.path.normpath(res.stdout.strip())
        return os.path.normpath(path)

    def add_safe_directory(self, target_path: str) -> GitResult:
        """Add target_path (and wildcard/normalized variant if UNC) to global safe.directory."""
        val = format_safe_directory_value(target_path)
        if not val:
            return GitResult(False, "", "", "路徑不可為空", -1)

        existing = self.run(["config", "--global", "--get-all", "safe.directory"], quiet=True)
        existing_vals = {line.strip() for line in existing.stdout.splitlines() if line.strip()}
        if val in existing_vals or "*" in existing_vals:
            return GitResult(True, f"safe.directory ({val})", f"已存在於 safe.directory: {val}", "", 0)

        res = self.run(["config", "--global", "--add", "safe.directory", val])
        # Also add raw forward-slash form for UNC paths as a fallback for older/newer Git builds
        norm = normalize_git_path(target_path).rstrip("/")
        if norm != val and norm not in existing_vals:
            self.run(["config", "--global", "--add", "safe.directory", norm], quiet=True)
        return res

    def auto_fix_dubious_ownership(self, error_text: str, fallback_path: str = "") -> GitResult:
        """Parse Git's exact suggested safe.directory value from stderr and register it."""
        m = re.search(r"safe\.directory\s+(.+)", error_text)
        if m:
            suggested = m.group(1).strip().strip("'\"")
            if suggested:
                return self.run(["config", "--global", "--add", "safe.directory", suggested])
        if fallback_path:
            return self.add_safe_directory(fallback_path)
        return GitResult(False, "", "", "無法從錯誤訊息辨識路徑", -1)

    def get_user_identity(self, cwd: str | None = None) -> tuple[str, str]:
        name_res = self.run(["config", "user.name"], cwd=cwd, quiet=True)
        email_res = self.run(["config", "user.email"], cwd=cwd, quiet=True)
        return name_res.stdout.strip(), email_res.stdout.strip()

    def set_user_identity(self, name: str, email: str, global_scope: bool = True, cwd: str | None = None) -> GitResult:
        scope = ["--global"] if global_scope else []
        r1 = self.run(["config", *scope, "user.name", name.strip()], cwd=None if global_scope else cwd)
        if not r1.ok:
            return r1
        return self.run(["config", *scope, "user.email", email.strip()], cwd=None if global_scope else cwd)

    def get_remotes(self, repo_path: str) -> dict[str, str]:
        res = self.run(["remote", "-v"], cwd=repo_path, quiet=True)
        remotes: dict[str, str] = {}
        if not res.ok:
            return remotes
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and (len(parts) < 3 or parts[2] == "(fetch)"):
                remotes[parts[0]] = parts[1]
        return remotes

    def get_status(self, repo_path: str) -> RepoStatus:
        status = RepoStatus(repo_path=repo_path)
        status.remotes = self.get_remotes(repo_path)

        git_dir_res = self.run(["rev-parse", "--git-dir"], cwd=repo_path, quiet=True)
        if git_dir_res.ok:
            git_dir = git_dir_res.stdout.strip()
            if not os.path.isabs(git_dir):
                git_dir = os.path.join(repo_path, git_dir)
            status.is_merging = os.path.exists(os.path.join(git_dir, "MERGE_HEAD"))
            status.is_rebasing = os.path.exists(os.path.join(git_dir, "rebase-merge")) or os.path.exists(
                os.path.join(git_dir, "rebase-apply")
            )

        res = self.run(["status", "--porcelain=v1", "-b", "-uall"], cwd=repo_path, quiet=True)
        if not res.ok:
            return status

        lines = res.stdout.splitlines()
        for idx, line in enumerate(lines):
            if idx == 0 and line.startswith("## "):
                header = line[3:].strip()
                if header.startswith("No commits yet on "):
                    status.branch = header.replace("No commits yet on ", "", 1).strip()
                elif header.startswith("HEAD (no branch)"):
                    status.branch = "HEAD (Detached)"
                    status.detached = True
                else:
                    # format: main...origin/main [ahead 1, behind 2]
                    m = re.match(r"^([^\.\s]+)(?:\.\.\.([^\s]+))?(?:\s+\[(.+)\])?", header)
                    if m:
                        status.branch = m.group(1) or ""
                        status.upstream = m.group(2) or ""
                        bracket = m.group(3) or ""
                        ma = re.search(r"ahead (\d+)", bracket)
                        mb = re.search(r"behind (\d+)", bracket)
                        if ma:
                            status.ahead = int(ma.group(1))
                        if mb:
                            status.behind = int(mb.group(1))
                continue

            if len(line) < 4:
                continue
            x = line[0]
            y = line[1]
            raw_path = line[3:]
            orig_path = ""
            file_path = raw_path
            if " -> " in raw_path and (x in ("R", "C") or y in ("R", "C")):
                orig_path, file_path = raw_path.split(" -> ", 1)
            file_path = file_path.strip('"')
            orig_path = orig_path.strip('"')
            status.changes.append(
                FileChange(
                    path=file_path,
                    index_status=x,
                    worktree_status=y,
                    orig_path=orig_path,
                )
            )
        return status

    def get_file_diff(self, repo_path: str, change: FileChange, scope: str = "all") -> str:
        full_path = os.path.join(repo_path, change.path)
        if change.is_untracked:
            if not os.path.isfile(full_path):
                return f"(新資料夾或無法讀取檔案: {change.path})"
            try:
                size = os.path.getsize(full_path)
                if size > 512 * 1024:
                    return f"(新檔案過大: {size / 1024:.1f} KB，不直接預覽內容)"
                with open(full_path, "rb") as fb:
                    sample = fb.read(4096)
                    if b"\x00" in sample:
                        return f"(二進位新檔案: {change.path}，大小 {size / 1024:.1f} KB)"
                with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.read().splitlines()
                header = [
                    f"diff --git a/{change.path} b/{change.path}",
                    "new file",
                    "--- /dev/null",
                    f"+++ b/{change.path}",
                    f"@@ -0,0 +1,{len(lines)} @@",
                ]
                return "\n".join(header + [f"+{ln}" for ln in lines[:1500]])
            except Exception as exc:
                return f"(讀取新檔案失敗: {exc})"

        if scope == "staged":
            res_cached = self.run(["diff", "--cached", "--", change.path], cwd=repo_path, quiet=True)
            if res_cached.ok and res_cached.stdout.strip():
                return res_cached.stdout
            return f"({change.path} 在已暫存區無文字差異或為二進位檔案)"

        if scope == "unstaged":
            res_wt = self.run(["diff", "--", change.path], cwd=repo_path, quiet=True)
            if res_wt.ok and res_wt.stdout.strip():
                return res_wt.stdout
            # Fallback if conflicted or newly deleted
            res_head = self.run(["diff", "HEAD", "--", change.path], cwd=repo_path, quiet=True)
            if res_head.ok and res_head.stdout.strip():
                return res_head.stdout
            return f"({change.path} 在工作區無文字差異或為二進位檔案)"

        # Default: combined diff against HEAD
        res = self.run(["diff", "HEAD", "--", change.path], cwd=repo_path, quiet=True)
        if res.ok and res.stdout.strip():
            return res.stdout

        res_cached = self.run(["diff", "--cached", "--", change.path], cwd=repo_path, quiet=True)
        if res_cached.ok and res_cached.stdout.strip():
            return res_cached.stdout

        res_wt = self.run(["diff", "--", change.path], cwd=repo_path, quiet=True)
        if res_wt.ok and res_wt.stdout.strip():
            return res_wt.stdout

        return f"({change.path} 無文字差異或為二進位檔案)"

    def get_branches(self, repo_path: str) -> tuple[list[BranchInfo], list[BranchInfo]]:
        local_branches: list[BranchInfo] = []
        remote_branches: list[BranchInfo] = []

        fmt = "%(HEAD)%09%(refname:short)%09%(upstream:short)%09%(objectname:short)%09%(contents:subject)"
        res_local = self.run(["for-each-ref", f"--format={fmt}", "refs/heads"], cwd=repo_path, quiet=True)
        if res_local.ok:
            for line in res_local.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) < 5:
                    continue
                head_mark, name, upstream, short_hash, subject = parts[:5]
                local_branches.append(
                    BranchInfo(
                        name=name,
                        is_current=(head_mark.strip() == "*"),
                        is_remote=False,
                        upstream=upstream,
                        commit_hash=short_hash,
                        subject=subject,
                    )
                )

        res_remote = self.run(["for-each-ref", f"--format={fmt}", "refs/remotes"], cwd=repo_path, quiet=True)
        if res_remote.ok:
            for line in res_remote.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) < 5:
                    continue
                _, name, upstream, short_hash, subject = parts[:5]
                if name.endswith("/HEAD"):
                    continue
                remote_branches.append(
                    BranchInfo(
                        name=name,
                        is_current=False,
                        is_remote=True,
                        upstream=upstream,
                        commit_hash=short_hash,
                        subject=subject,
                    )
                )

        return local_branches, remote_branches

    def get_log(self, repo_path: str, limit: int = 120, search: str = "") -> list[CommitEntry]:
        sep = "\x1f"
        args = [
            "log",
            "--all",
            "--graph",
            f"-n{limit}",
            f"--pretty=format:{sep}%h{sep}%H{sep}%D{sep}%s{sep}%an{sep}%cr",
        ]
        if search.strip():
            args.append(f"--grep={search.strip()}")
            args.append("-i")

        res = self.run(args, cwd=repo_path, quiet=True)
        entries: list[CommitEntry] = []
        if not res.ok:
            return entries

        for line in res.stdout.splitlines():
            if sep not in line:
                continue
            parts = line.split(sep)
            if len(parts) < 7:
                continue
            graph, short_h, full_h, refs, subject, author, rel_date = parts[:7]
            entries.append(
                CommitEntry(
                    graph=graph.rstrip(),
                    short_hash=short_h,
                    full_hash=full_h,
                    refs=refs,
                    subject=subject,
                    author=author,
                    rel_date=rel_date,
                )
            )
        return entries

    def get_commit_details(self, repo_path: str, commit_hash: str) -> str:
        res = self.run(
            ["show", "--stat", "--patch", "--format=fuller", commit_hash],
            cwd=repo_path,
            quiet=True,
        )
        if not res.ok:
            return res.stderr or "無法讀取此 Commit 的詳細內容"
        text = res.stdout
        if len(text) > 300_000:
            text = text[:300_000] + "\n\n... (Diff 過長，已截斷顯示)"
        return text

    def fetch(self, repo_path: str, remote: str = "origin") -> GitResult:
        return self.run(["fetch", remote, "--prune"], cwd=repo_path)

    def pull(self, repo_path: str, remote: str = "origin", branch: str | None = None) -> GitResult:
        args = ["pull", remote]
        if branch:
            args.append(branch)
        return self.run(args, cwd=repo_path)

    def push(self, repo_path: str, remote: str = "origin", branch: str | None = None, set_upstream: bool = True) -> GitResult:
        target_branch = branch
        if not target_branch:
            st = self.get_status(repo_path)
            target_branch = st.branch
        args = ["push"]
        if set_upstream:
            args.append("-u")
        args.append(remote)
        if target_branch and not target_branch.startswith("HEAD"):
            args.append(target_branch)
        return self.run(args, cwd=repo_path)

    def commit_files(
        self,
        repo_path: str,
        files: list[str],
        message: str,
        push_after: bool = False,
        remote: str = "origin",
        is_merging: bool = False,
    ) -> GitResult:
        msg = message.strip()
        if not msg:
            return GitResult(False, "", "", "請輸入 Commit 提交訊息", -1)

        if not is_merging:
            # Clear previously staged files so only user-checked files get committed
            # Note: git reset may fail on an initial unborn repo; ignore error in that case
            self.run(["reset"], cwd=repo_path, quiet=True)

        if files:
            add_res = self.run(["add", "-A", "--", *files], cwd=repo_path)
            if not add_res.ok:
                return add_res
        elif not is_merging:
            return GitResult(False, "", "", "請至少勾選一個要提交的檔案", -1)

        commit_res = self.run(["commit", "-m", msg], cwd=repo_path)
        if not commit_res.ok:
            return commit_res

        if push_after:
            push_res = self.push(repo_path, remote=remote)
            if not push_res.ok:
                push_res.hint = (
                    "✅ 本機 Commit 已成功，但 Push 失敗：\n" + (push_res.hint or push_res.stderr)
                )
                return push_res
            return GitResult(
                ok=True,
                command=f"{commit_res.command} && {push_res.command}",
                stdout=commit_res.stdout + "\n" + push_res.stdout,
                stderr=push_res.stderr,
                returncode=0,
            )

        return commit_res

    def discard_file(self, repo_path: str, change: FileChange) -> GitResult:
        if change.is_untracked:
            full_path = os.path.join(repo_path, change.path)
            try:
                if os.path.isdir(full_path):
                    shutil.rmtree(full_path)
                elif os.path.exists(full_path):
                    os.remove(full_path)
                self._emit_log(f"已刪除未追蹤檔案: {change.path}")
                return GitResult(True, f"rm {change.path}", f"已刪除 {change.path}", "", 0)
            except Exception as exc:
                return GitResult(False, f"rm {change.path}", "", str(exc), -1)

        # Restore both index and working tree
        res = self.run(["restore", "--staged", "--worktree", "--", change.path], cwd=repo_path)
        if not res.ok:
            # Fallback for older git versions
            self.run(["reset", "HEAD", "--", change.path], cwd=repo_path, quiet=True)
            res = self.run(["checkout", "--", change.path], cwd=repo_path)
        return res

    def create_branch(
        self,
        repo_path: str,
        new_branch: str,
        base_branch: str | None = None,
        checkout: bool = True,
    ) -> GitResult:
        name = new_branch.strip()
        if not name:
            return GitResult(False, "", "", "請輸入新分支名稱", -1)
        if checkout:
            args = ["checkout", "-b", name]
            if base_branch:
                args.append(base_branch)
            return self.run(args, cwd=repo_path)
        args = ["branch", name]
        if base_branch:
            args.append(base_branch)
        return self.run(args, cwd=repo_path)

    def checkout_branch(self, repo_path: str, branch_name: str, is_remote: bool = False) -> GitResult:
        if is_remote:
            # e.g., origin/feat/login -> create local tracking branch feat/login if not exists
            local_name = branch_name.split("/", 1)[1] if "/" in branch_name else branch_name
            local_branches, _ = self.get_branches(repo_path)
            if any(b.name == local_name for b in local_branches):
                return self.run(["checkout", local_name], cwd=repo_path)
            return self.run(["checkout", "-b", local_name, "--track", branch_name], cwd=repo_path)
        return self.run(["checkout", branch_name], cwd=repo_path)

    def delete_branch(self, repo_path: str, branch_name: str, force: bool = False) -> GitResult:
        flag = "-D" if force else "-d"
        return self.run(["branch", flag, branch_name], cwd=repo_path)

    def merge_branch(self, repo_path: str, source_branch: str) -> GitResult:
        return self.run(["merge", "--no-ff", source_branch], cwd=repo_path)

    def merge_into_target(
        self,
        repo_path: str,
        source_branch: str,
        target_branch: str = "main",
        pull_first: bool = True,
        push_after: bool = False,
        remote: str = "origin",
    ) -> GitResult:
        st = self.get_status(repo_path)
        if st.changes:
            return GitResult(
                False,
                "merge wizard",
                "",
                "目前工作區有未提交的檔案，請先提交或暫存 (Stash) 後再執行合併。",
                -1,
                hint="避免未提交的修改在切換分支或合併時遺失。",
            )

        if st.branch != target_branch:
            r_co = self.checkout_branch(repo_path, target_branch)
            if not r_co.ok:
                return r_co

        if pull_first and remote in st.remotes:
            r_pull = self.pull(repo_path, remote=remote, branch=target_branch)
            if not r_pull.ok:
                return r_pull

        r_merge = self.merge_branch(repo_path, source_branch)
        if not r_merge.ok:
            return r_merge

        if push_after and remote in st.remotes:
            r_push = self.push(repo_path, remote=remote, branch=target_branch)
            if not r_push.ok:
                r_push.hint = "✅ 分支已成功合併，但 Push 失敗：\n" + (r_push.hint or r_push.stderr)
                return r_push
            return GitResult(
                True,
                f"merge {source_branch} -> {target_branch} & push",
                f"已成功將 {source_branch} 合併進 {target_branch} 並推送到 {remote}！\n"
                + r_merge.stdout
                + "\n"
                + r_push.stdout,
                r_push.stderr,
                0,
            )

        return r_merge

    def abort_merge(self, repo_path: str) -> GitResult:
        return self.run(["merge", "--abort"], cwd=repo_path)

    def stash_push(self, repo_path: str, message: str = "") -> GitResult:
        args = ["stash", "push", "-u"]
        if message.strip():
            args.extend(["-m", message.strip()])
        return self.run(args, cwd=repo_path)

    def stash_pop(self, repo_path: str) -> GitResult:
        return self.run(["stash", "pop"], cwd=repo_path)

    def set_remote_url(self, repo_path: str, remote_name: str, url: str) -> GitResult:
        clean_url = normalize_git_path(url)
        if not clean_url:
            return GitResult(False, "", "", "遠端路徑不可為空", -1)
        remotes = self.get_remotes(repo_path)
        if remote_name in remotes:
            return self.run(["remote", "set-url", remote_name, clean_url], cwd=repo_path)
        return self.run(["remote", "add", remote_name, clean_url], cwd=repo_path)

    # --- Setup Wizard Operations ---

    def create_bare_shared_repo(
        self,
        local_repo_path: str,
        shared_target_path: str,
        reconfigure_local: bool = True,
        azure_remote_name: str = "azure",
    ) -> GitResult:
        if not self.is_git_repo(local_repo_path):
            return GitResult(False, "", "", "來源資料夾不是有效的 Git 專案。", -1)

        target_norm = normalize_git_path(shared_target_path)
        if not target_norm:
            return GitResult(False, "", "", "請輸入共用資料夾目標路徑（例如 //192.168.1.10/Share/project.git）。", -1)

        if not target_norm.endswith(".git"):
            target_norm = target_norm.rstrip("/") + ".git"

        res = self.run(["clone", "--bare", normalize_git_path(local_repo_path), target_norm])
        if not res.ok:
            return res

        self.add_safe_directory(target_norm)

        if reconfigure_local:
            r_conn = self.connect_existing_to_shared(local_repo_path, target_norm, azure_remote_name=azure_remote_name)
            if not r_conn.ok:
                return r_conn
            return GitResult(
                True,
                "create_bare_shared_repo",
                f"✅ 已成功建立共用 Bare Repo：{target_norm}\n"
                f"✅ 已將本機 origin 指向共用資料夾，並保留原有遠端為 {azure_remote_name}！",
                "",
                0,
            )

        return GitResult(True, res.command, f"✅ 已成功建立共用 Bare Repo：{target_norm}", "", 0)

    def clone_shared_repo(self, shared_path: str, local_dest_path: str) -> GitResult:
        shared_norm = normalize_git_path(shared_path)
        dest_norm = normalize_git_path(local_dest_path)
        if not shared_norm or not dest_norm:
            return GitResult(False, "", "", "請填寫共用資料夾路徑與本機存放資料夾。", -1)

        self.add_safe_directory(shared_norm)
        res = self.run(["clone", shared_norm, dest_norm])
        if not res.ok and "dubious ownership" in res.stderr.lower():
            self.auto_fix_dubious_ownership(res.stderr, shared_norm)
            res = self.run(["clone", shared_norm, dest_norm])
        return res

    def connect_existing_to_shared(
        self,
        local_repo_path: str,
        shared_path: str,
        azure_remote_name: str = "azure",
    ) -> GitResult:
        if not self.is_git_repo(local_repo_path):
            return GitResult(False, "", "", "選擇的本機資料夾不是 Git 專案。", -1)

        shared_norm = normalize_git_path(shared_path)
        if not shared_norm:
            return GitResult(False, "", "", "請輸入共用資料夾路徑。", -1)

        self.add_safe_directory(shared_norm)
        remotes = self.get_remotes(local_repo_path)

        if "origin" in remotes:
            current_origin = normalize_git_path(remotes["origin"])
            if current_origin.lower() != shared_norm.lower():
                if azure_remote_name not in remotes:
                    r_ren = self.run(["remote", "rename", "origin", azure_remote_name], cwd=local_repo_path)
                    if not r_ren.ok:
                        return r_ren
                    r_add = self.run(["remote", "add", "origin", shared_norm], cwd=local_repo_path)
                    if not r_add.ok:
                        return r_add
                else:
                    r_set = self.run(["remote", "set-url", "origin", shared_norm], cwd=local_repo_path)
                    if not r_set.ok:
                        return r_set
        else:
            r_add = self.run(["remote", "add", "origin", shared_norm], cwd=local_repo_path)
            if not r_add.ok:
                return r_add

        r_fetch = self.fetch(local_repo_path, "origin")
        if not r_fetch.ok and "dubious ownership" in r_fetch.stderr.lower():
            self.auto_fix_dubious_ownership(r_fetch.stderr, shared_norm)
            r_fetch = self.fetch(local_repo_path, "origin")

        if not r_fetch.ok:
            return r_fetch

        # Update upstream tracking for current branch if it exists on origin
        st = self.get_status(local_repo_path)
        if st.branch and not st.detached:
            self.run(["branch", "--set-upstream-to", f"origin/{st.branch}", st.branch], cwd=local_repo_path, quiet=True)

        return GitResult(
            True,
            "connect_existing_to_shared",
            f"✅ 已成功連線至共用資料夾：{shared_norm}",
            "",
            0,
        )

    # --- Azure Sync Operations ---

    def sync_to_azure(
        self,
        repo_path: str,
        branch: str,
        team_remote: str = "origin",
        azure_remote: str = "azure",
    ) -> GitResult:
        remotes = self.get_remotes(repo_path)
        if azure_remote not in remotes:
            return GitResult(False, "", "", f"尚未設定名為「{azure_remote}」的 Azure DevOps 遠端網址。", -1)

        st = self.get_status(repo_path)
        if st.changes:
            return GitResult(False, "", "", "工作區有未提交的變更，請先提交或暫存後再同步回 Azure。", -1)

        if st.branch != branch:
            r_co = self.checkout_branch(repo_path, branch)
            if not r_co.ok:
                return r_co

        if team_remote in remotes:
            r_pull = self.pull(repo_path, remote=team_remote, branch=branch)
            if not r_pull.ok:
                return r_pull

        r_push = self.push(repo_path, remote=azure_remote, branch=branch, set_upstream=False)
        if not r_push.ok:
            return r_push

        return GitResult(
            True,
            f"sync {branch} -> {azure_remote}",
            f"✅ 已將最新進度（分支 {branch}）同步推回 Azure DevOps ({remotes[azure_remote]})！",
            r_push.stderr,
            0,
        )

    def sync_from_azure(
        self,
        repo_path: str,
        branch: str,
        team_remote: str = "origin",
        azure_remote: str = "azure",
    ) -> GitResult:
        remotes = self.get_remotes(repo_path)
        if azure_remote not in remotes:
            return GitResult(False, "", "", f"尚未設定名為「{azure_remote}」的 Azure DevOps 遠端網址。", -1)

        st = self.get_status(repo_path)
        if st.changes:
            return GitResult(False, "", "", "工作區有未提交的變更，請先提交或暫存後再從 Azure 拉取。", -1)

        if st.branch != branch:
            r_co = self.checkout_branch(repo_path, branch)
            if not r_co.ok:
                return r_co

        r_pull = self.pull(repo_path, remote=azure_remote, branch=branch)
        if not r_pull.ok:
            return r_pull

        if team_remote in remotes:
            r_push = self.push(repo_path, remote=team_remote, branch=branch, set_upstream=False)
            if not r_push.ok:
                return r_push

        return GitResult(
            True,
            f"sync {azure_remote} -> {team_remote}",
            f"✅ 已從 Azure DevOps 拉取分支 {branch} 並同步至團隊共用資料夾！",
            "",
            0,
        )

    # ------------------------------------------------------------------
    # Sourcetree-grade Features: Staging, Amend, Conflicts, .gitignore
    # ------------------------------------------------------------------
    def stage_file(self, repo_path: str, file_path: str) -> GitResult:
        return self.run(["add", "-A", "--", file_path], cwd=repo_path)

    def unstage_file(self, repo_path: str, file_path: str) -> GitResult:
        res = self.run(["restore", "--staged", "--", file_path], cwd=repo_path)
        if not res.ok:
            res = self.run(["reset", "HEAD", "--", file_path], cwd=repo_path)
            if not res.ok:
                # Initial commit repo (no HEAD yet)
                res = self.run(["rm", "--cached", "--", file_path], cwd=repo_path)
        return res

    def stage_all(self, repo_path: str) -> GitResult:
        return self.run(["add", "-A"], cwd=repo_path)

    def unstage_all(self, repo_path: str) -> GitResult:
        res = self.run(["reset"], cwd=repo_path)
        if not res.ok:
            res = self.run(["rm", "-r", "--cached", "."], cwd=repo_path)
        return res

    def get_last_commit_message(self, repo_path: str) -> str:
        res = self.run(["log", "-1", "--pretty=%B"], cwd=repo_path, quiet=True)
        return res.stdout.strip() if res.ok else ""

    def commit_staged(
        self,
        repo_path: str,
        message: str,
        amend: bool = False,
        push_after: bool = False,
        remote: str = "origin",
    ) -> GitResult:
        msg = message.strip()
        if not msg:
            return GitResult(False, "", "", "請輸入 Commit 提交訊息", -1)

        args = ["commit"]
        if amend:
            args.append("--amend")
        args.extend(["-m", msg])
        commit_res = self.run(args, cwd=repo_path)
        if not commit_res.ok:
            return commit_res

        if push_after:
            push_res = self.push(repo_path, remote=remote)
            if not push_res.ok:
                push_res.hint = "✅ 本機 Commit 已成功，但 Push 失敗：\n" + (push_res.hint or push_res.stderr)
                return push_res
            return GitResult(
                ok=True,
                command=f"{commit_res.command} && {push_res.command}",
                stdout=commit_res.stdout + "\n" + push_res.stdout,
                stderr=push_res.stderr,
                returncode=0,
            )
        return commit_res

    def resolve_conflict(self, repo_path: str, file_path: str, strategy: str) -> GitResult:
        """Resolve a conflicted file by taking 'ours' or 'theirs' and staging it."""
        if strategy not in ("ours", "theirs"):
            return GitResult(False, "", "", "無效的衝突解決策略", -1)
        r1 = self.run(["checkout", f"--{strategy}", "--", file_path], cwd=repo_path)
        if not r1.ok:
            return r1
        return self.run(["add", "--", file_path], cwd=repo_path)

    def add_to_gitignore(self, repo_path: str, pattern: str) -> GitResult:
        pat = pattern.strip().replace("\\", "/")
        if not pat:
            return GitResult(False, "", "", "忽略規則不可為空", -1)
        gi_path = Path(repo_path) / ".gitignore"
        try:
            existing_lines: list[str] = []
            if gi_path.exists():
                existing_lines = gi_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if pat in {ln.strip() for ln in existing_lines}:
                return GitResult(True, f".gitignore += {pat}", f"規則「{pat}」已存在於 .gitignore", "", 0)
            with gi_path.open("a", encoding="utf-8") as f:
                if existing_lines and existing_lines[-1] != "":
                    f.write("\n")
                f.write(pat + "\n")
            self._emit_log(f"已將「{pat}」加入 .gitignore")
            return GitResult(True, f".gitignore += {pat}", f"已將「{pat}」加入 .gitignore", "", 0)
        except Exception as exc:
            return GitResult(False, ".gitignore", "", str(exc), -1)

    # ------------------------------------------------------------------
    # Structured Commit Graph & Commit Actions (Cherry-pick, Revert, Reset)
    # ------------------------------------------------------------------
    def _parse_refs(self, raw_refs: str) -> list[dict[str, str]]:
        parsed: list[dict[str, str]] = []
        if not raw_refs.strip():
            return parsed
        for token in [t.strip() for t in raw_refs.split(",") if t.strip()]:
            if token.startswith("HEAD -> "):
                parsed.append({"kind": "head", "name": token.replace("HEAD -> ", "", 1).strip()})
            elif token == "HEAD":
                parsed.append({"kind": "head", "name": "HEAD"})
            elif token.startswith("tag: "):
                parsed.append({"kind": "tag", "name": token.replace("tag: ", "", 1).strip()})
            elif "/" in token and not token.startswith("feat/") and not token.startswith("fix/"):
                # Remote ref like origin/main or azure/main
                parsed.append({"kind": "remote", "name": token})
            else:
                parsed.append({"kind": "local", "name": token})
        return parsed

    def get_log_graph(
        self,
        repo_path: str,
        limit: int = 100,
        scope: str = "all",
        search: str = "",
        author: str = "",
        file_path: str = "",
    ) -> list[GraphCommit]:
        sep = "\x1f"
        args = [
            "log",
            "--topo-order",
            f"-n{limit}",
            "--date=short",
            f"--pretty=format:%H{sep}%h{sep}%P{sep}%D{sep}%s{sep}%an{sep}%ad{sep}%cr",
        ]
        if scope == "all":
            args.insert(1, "--all")
        if search.strip():
            args.extend([f"--grep={search.strip()}", "-i"])
        if author.strip():
            args.extend([f"--author={author.strip()}", "-i"])
        if file_path.strip():
            args.extend(["--", file_path.strip()])

        res = self.run(args, cwd=repo_path, quiet=True)
        commits: list[GraphCommit] = []
        if not res.ok:
            return commits

        # Collect actual remote names to distinguish remote refs from local slash branches like feat/foo
        remote_names = set(self.get_remotes(repo_path).keys())

        for line in res.stdout.splitlines():
            parts = line.split(sep)
            if len(parts) < 8:
                continue
            full_h, short_h, parents_raw, refs_raw, subject, auth, short_date, rel_date = parts[:8]
            parsed_refs: list[dict[str, str]] = []
            for token in [t.strip() for t in refs_raw.split(",") if t.strip()]:
                if token.startswith("HEAD -> "):
                    parsed_refs.append({"kind": "head", "name": token.replace("HEAD -> ", "", 1).strip()})
                elif token == "HEAD":
                    parsed_refs.append({"kind": "head", "name": "HEAD"})
                elif token.startswith("tag: "):
                    parsed_refs.append({"kind": "tag", "name": token.replace("tag: ", "", 1).strip()})
                elif "/" in token and token.split("/", 1)[0] in remote_names:
                    if not token.endswith("/HEAD"):
                        parsed_refs.append({"kind": "remote", "name": token})
                else:
                    parsed_refs.append({"kind": "local", "name": token})

            commits.append(
                GraphCommit(
                    full_hash=full_h,
                    short_hash=short_h,
                    parents=[p for p in parents_raw.split() if p],
                    refs=parsed_refs,
                    subject=subject,
                    author=auth,
                    short_date=short_date,
                    rel_date=rel_date,
                )
            )
        return commits

    def get_commit_files(self, repo_path: str, commit_hash: str) -> list[dict[str, str]]:
        res = self.run(
            ["show", "--name-status", "--format=", commit_hash],
            cwd=repo_path,
            quiet=True,
        )
        files: list[dict[str, str]] = []
        if not res.ok:
            return files
        label_map = {"A": "新增", "M": "修改", "D": "刪除", "R": "改名", "C": "複製"}
        for line in res.stdout.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            code = parts[0][0]
            path = parts[-1].strip('"')
            files.append({"status": label_map.get(code, code), "code": code, "path": path})
        return files

    def get_commit_file_diff(self, repo_path: str, commit_hash: str, file_path: str) -> str:
        res = self.run(["show", "--patch", "--format=", commit_hash, "--", file_path], cwd=repo_path, quiet=True)
        return res.stdout if res.ok else (res.stderr or "無法讀取差異")

    def cherry_pick(self, repo_path: str, commit_hash: str) -> GitResult:
        return self.run(["cherry-pick", commit_hash], cwd=repo_path)

    def revert_commit(self, repo_path: str, commit_hash: str) -> GitResult:
        return self.run(["revert", "--no-edit", commit_hash], cwd=repo_path)

    def reset_to_commit(self, repo_path: str, commit_hash: str, mode: str = "mixed") -> GitResult:
        if mode not in ("soft", "mixed", "hard"):
            return GitResult(False, "", "", "無效的 Reset 模式", -1)
        return self.run(["reset", f"--{mode}", commit_hash], cwd=repo_path)

    def checkout_commit(self, repo_path: str, commit_hash: str) -> GitResult:
        return self.run(["checkout", commit_hash], cwd=repo_path)

    # ------------------------------------------------------------------
    # Full Stash Management
    # ------------------------------------------------------------------
    def get_stashes(self, repo_path: str) -> list[StashEntry]:
        sep = "\x1f"
        res = self.run(["stash", "list", f"--pretty=format:%gd{sep}%gs{sep}%cr"], cwd=repo_path, quiet=True)
        entries: list[StashEntry] = []
        if not res.ok:
            return entries
        for line in res.stdout.splitlines():
            parts = line.split(sep)
            if len(parts) < 3:
                continue
            entries.append(StashEntry(ref=parts[0], message=parts[1], rel_date=parts[2]))
        return entries

    def stash_push_ex(self, repo_path: str, message: str = "", include_untracked: bool = True) -> GitResult:
        args = ["stash", "push"]
        if include_untracked:
            args.append("-u")
        if message.strip():
            args.extend(["-m", message.strip()])
        return self.run(args, cwd=repo_path)

    def get_stash_diff(self, repo_path: str, stash_ref: str) -> str:
        res = self.run(["stash", "show", "-p", "--include-untracked", stash_ref], cwd=repo_path, quiet=True)
        if not res.ok or not res.stdout.strip():
            res = self.run(["stash", "show", "-p", stash_ref], cwd=repo_path, quiet=True)
        return res.stdout if res.ok else (res.stderr or "無法讀取此暫存差異")

    def stash_apply(self, repo_path: str, stash_ref: str) -> GitResult:
        return self.run(["stash", "apply", stash_ref], cwd=repo_path)

    def stash_pop_ref(self, repo_path: str, stash_ref: str = "") -> GitResult:
        args = ["stash", "pop"]
        if stash_ref:
            args.append(stash_ref)
        return self.run(args, cwd=repo_path)

    def stash_drop(self, repo_path: str, stash_ref: str) -> GitResult:
        return self.run(["stash", "drop", stash_ref], cwd=repo_path)

    # ------------------------------------------------------------------
    # Tags & Advanced Branch Operations
    # ------------------------------------------------------------------
    def get_tags(self, repo_path: str) -> list[TagInfo]:
        fmt = "%(refname:short)%09%(objectname:short)%09%(creatordate:short)%09%(contents:subject)"
        res = self.run(["for-each-ref", "--sort=-creatordate", f"--format={fmt}", "refs/tags"], cwd=repo_path, quiet=True)
        tags: list[TagInfo] = []
        if not res.ok:
            return tags
        for line in res.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 4:
                continue
            tags.append(TagInfo(name=parts[0], commit_hash=parts[1], date=parts[2], subject=parts[3]))
        return tags

    def create_tag(self, repo_path: str, tag_name: str, target: str = "HEAD", message: str = "") -> GitResult:
        name = tag_name.strip().replace(" ", "-")
        if not name:
            return GitResult(False, "", "", "請輸入標籤名稱（例如 v1.0.0）", -1)
        if message.strip():
            return self.run(["tag", "-a", name, target or "HEAD", "-m", message.strip()], cwd=repo_path)
        return self.run(["tag", name, target or "HEAD"], cwd=repo_path)

    def delete_tag(self, repo_path: str, tag_name: str) -> GitResult:
        return self.run(["tag", "-d", tag_name], cwd=repo_path)

    def push_tags(self, repo_path: str, remote: str = "origin") -> GitResult:
        return self.run(["push", remote, "--tags"], cwd=repo_path)

    def rename_branch(self, repo_path: str, old_name: str, new_name: str) -> GitResult:
        clean = new_name.strip().replace(" ", "-")
        if not clean:
            return GitResult(False, "", "", "請輸入新的分支名稱", -1)
        return self.run(["branch", "-m", old_name, clean], cwd=repo_path)

    def rebase_branch(self, repo_path: str, onto_branch: str) -> GitResult:
        return self.run(["rebase", onto_branch], cwd=repo_path)

    def rebase_abort(self, repo_path: str) -> GitResult:
        return self.run(["rebase", "--abort"], cwd=repo_path)

    def rebase_continue(self, repo_path: str) -> GitResult:
        return self.run(["rebase", "--continue"], cwd=repo_path)

    def delete_remote_branch(self, repo_path: str, remote_branch_name: str) -> GitResult:
        if "/" not in remote_branch_name:
            return GitResult(False, "", "", f"無效的遠端分支格式：{remote_branch_name}", -1)
        remote_name, branch_name = remote_branch_name.split("/", 1)
        return self.run(["push", remote_name, "--delete", branch_name], cwd=repo_path)
