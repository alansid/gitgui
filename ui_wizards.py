from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from git_service import GitResult, GitService, normalize_git_path
from ui_icons import make_app_icon, make_icon
from ui_theme import ModernCheckBox, enable_windows_titlebar_theme, get_tokens


def _make_dialog_header(icon_name: str, icon_color: str, title: str, subtitle: str) -> QFrame:
    hdr = QFrame()
    hdr.setObjectName("DialogHeader")
    h = QHBoxLayout(hdr)
    h.setContentsMargins(20, 16, 20, 16)
    h.setSpacing(12)

    ic = QLabel()
    ic.setPixmap(make_icon(icon_name, icon_color, 26).pixmap(26, 26))
    ic.setFixedSize(28, 28)
    h.addWidget(ic)

    col = QVBoxLayout()
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(2)
    t = QLabel(title)
    t.setObjectName("PageTitle")
    s = QLabel(subtitle)
    s.setObjectName("MutedLabel")
    s.setWordWrap(True)
    col.addWidget(t)
    col.addWidget(s)
    h.addLayout(col, 1)
    return hdr


class SetupWizardDialog(QDialog):
    """All-in-one setup wizard for shared folder bare repo, cloning, reconnecting, and Windows permissions."""

    def __init__(
        self,
        git_service: GitService,
        current_repo: str = "",
        last_shared_dir: str = "",
        on_repo_ready: Callable[[str], None] | None = None,
        on_shared_used: Callable[[str], None] | None = None,
        theme: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.git = git_service
        self.current_repo = current_repo
        self.last_shared_dir = last_shared_dir
        self.on_repo_ready = on_repo_ready
        self.on_shared_used = on_shared_used
        self.theme = theme
        t = get_tokens(theme)

        self.setWindowTitle("連線精靈 — 共用資料夾 Git 設定")
        self.setWindowIcon(make_app_icon())
        self.resize(780, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(
            _make_dialog_header(
                "wizard",
                t["primary"],
                "連線與權限設定精靈",
                "選擇符合你目前情境的分頁，自動處理 Windows 共用資料夾權限 (safe.directory) 與遠端綁定。",
            )
        )

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_create_bare_tab(), "1. 建立共用 Repo（組長）")
        self.tabs.addTab(self._build_clone_tab(), "2. 下載共用專案（同事）")
        self.tabs.addTab(self._build_reconnect_tab(), "3. 現有專案改連共用")
        self.tabs.addTab(self._build_fix_tab(), "4. 修復權限與使用者")
        layout.addWidget(self.tabs, 1)

        out_label = QLabel("執行紀錄")
        out_label.setObjectName("SectionCaption")
        layout.addWidget(out_label)

        self.output_box = QPlainTextEdit()
        self.output_box.setReadOnly(True)
        self.output_box.setMaximumHeight(124)
        self.output_box.setFont(QFont("Consolas", 9))
        layout.addWidget(self.output_box)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("完成並關閉")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        root.addWidget(body, 1)
        enable_windows_titlebar_theme(self, dark=(self.theme == "dark"))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        enable_windows_titlebar_theme(self, dark=(self.theme == "dark"))

    def _append_out(self, text: str) -> None:
        self.output_box.appendPlainText(text)
        self.output_box.verticalScrollBar().setValue(self.output_box.verticalScrollBar().maximum())

    def _show_result(self, res: GitResult, repo_to_open: str = "") -> None:
        self._append_out(f"$ {res.command}\n{res.combined_output}\n" + "-" * 50)
        if res.ok:
            QMessageBox.information(self, "執行成功", res.stdout.strip() or "操作已完成！")
            if repo_to_open and self.on_repo_ready:
                self.on_repo_ready(repo_to_open)
        else:
            QMessageBox.warning(self, "執行失敗", res.combined_output or "發生未知錯誤")

    def _pick_dir(self, target_edit: QLineEdit, title: str, append_repo_git: bool = False) -> None:
        start = target_edit.text().strip() or self.current_repo or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, title, start)
        if not chosen:
            return
        if append_repo_git:
            src_name = Path(self.bare_src_edit.text().strip() or "project").name
            if not src_name.endswith(".git"):
                src_name += ".git"
            chosen = os.path.join(chosen, src_name)
        target_edit.setText(chosen)

    def _build_create_bare_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(14)

        desc = QLabel(
            "【只需由其中一位成員執行一次】\n"
            "將你本機最新的 Git 專案複製成純資料庫 (--bare) 放到區網共用資料夾或 NAS（勿放 OneDrive / Google Drive）。\n"
            "完成後把共用資料夾路徑傳給另外兩位同事即可開始合作！"
        )
        desc.setObjectName("MutedLabel")
        desc.setWordWrap(True)
        v.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(10)

        self.bare_src_edit = QLineEdit(self.current_repo)
        self.bare_src_edit.setPlaceholderText(r"例如：C:\Projects\MyApp")
        src_row = QHBoxLayout()
        src_row.addWidget(self.bare_src_edit, 1)
        b_src = QPushButton("瀏覽...")
        b_src.clicked.connect(lambda: self._pick_dir(self.bare_src_edit, "選擇本機現有 Git 專案資料夾"))
        src_row.addWidget(b_src)
        form.addRow("本機專案路徑：", src_row)

        self.bare_dst_edit = QLineEdit(self.last_shared_dir)
        self.bare_dst_edit.setPlaceholderText(r"例如：\\192.168.1.10\GitShare\MyApp.git 或 Z:\GitShare\MyApp.git")
        dst_row = QHBoxLayout()
        dst_row.addWidget(self.bare_dst_edit, 1)
        b_dst = QPushButton("瀏覽...")
        b_dst.clicked.connect(
            lambda: self._pick_dir(self.bare_dst_edit, "選擇共用資料夾存放位置", append_repo_git=True)
        )
        dst_row.addWidget(b_dst)
        form.addRow("共用目標路徑：", dst_row)

        v.addLayout(form)

        self.bare_reconfig_chk = ModernCheckBox(
            "建立後，自動將此本機專案的 origin 指向共用資料夾，並把原本的 Azure origin 改名保留為「azure」（推薦）",
            theme=self.theme,
        )
        self.bare_reconfig_chk.setChecked(True)
        self.bare_reconfig_chk.setMinimumHeight(24)
        v.addWidget(self.bare_reconfig_chk)

        run_btn = QPushButton(" 建立共用 Bare Repo")
        run_btn.setObjectName("SuccessBtn")
        run_btn.setIcon(make_icon("plus", "#ffffff", 15))
        run_btn.setMinimumHeight(40)
        run_btn.clicked.connect(self._do_create_bare)
        v.addWidget(run_btn)
        v.addStretch()
        return w

    def _do_create_bare(self) -> None:
        src = self.bare_src_edit.text().strip()
        dst = self.bare_dst_edit.text().strip()
        if not src or not dst:
            QMessageBox.warning(self, "欄位未填寫", "請填寫本機專案路徑與共用資料夾目標路徑。")
            return
        if self.on_shared_used:
            self.on_shared_used(dst)
        res = self.git.create_bare_shared_repo(
            local_repo_path=src,
            shared_target_path=dst,
            reconfigure_local=self.bare_reconfig_chk.isChecked(),
        )
        self._show_result(res, repo_to_open=src if res.ok else "")

    def _build_clone_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(14)

        desc = QLabel(
            "【給還沒下載專案的同事使用】\n"
            "輸入組長提供的共用資料夾 .git 路徑，以及想下載到本機哪裡。\n"
            "工具會自動先幫你設定 safe.directory 權限再執行 Clone。"
        )
        desc.setObjectName("MutedLabel")
        desc.setWordWrap(True)
        v.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(10)

        self.clone_src_edit = QLineEdit(self.last_shared_dir)
        self.clone_src_edit.setPlaceholderText(r"例如：\\192.168.1.10\GitShare\MyApp.git")
        r1 = QHBoxLayout()
        r1.addWidget(self.clone_src_edit, 1)
        b1 = QPushButton("瀏覽...")
        b1.clicked.connect(lambda: self._pick_dir(self.clone_src_edit, "選擇共用資料夾 .git 路徑"))
        r1.addWidget(b1)
        form.addRow("共用 .git 路徑：", r1)

        self.clone_dst_edit = QLineEdit()
        self.clone_dst_edit.setPlaceholderText(r"例如：C:\Projects\MyApp（不存在的資料夾會自動建立）")
        r2 = QHBoxLayout()
        r2.addWidget(self.clone_dst_edit, 1)
        b2 = QPushButton("瀏覽...")
        b2.clicked.connect(self._pick_clone_dest)
        r2.addWidget(b2)
        form.addRow("下載到本機：", r2)

        v.addLayout(form)

        run_btn = QPushButton(" 一鍵下載並開啟專案 (Clone)")
        run_btn.setObjectName("PrimaryBtn")
        run_btn.setIcon(make_icon("pull", "#ffffff", 15))
        run_btn.setMinimumHeight(40)
        run_btn.clicked.connect(self._do_clone)
        v.addWidget(run_btn)
        v.addStretch()
        return w

    def _pick_clone_dest(self) -> None:
        base = QFileDialog.getExistingDirectory(self, "選擇要存放專案的父資料夾", str(Path.home()))
        if not base:
            return
        src = normalize_git_path(self.clone_src_edit.text().strip()).rstrip("/")
        repo_name = Path(src).name if src else "project"
        if repo_name.endswith(".git"):
            repo_name = repo_name[:-4]
        self.clone_dst_edit.setText(os.path.join(base, repo_name or "project"))

    def _do_clone(self) -> None:
        src = self.clone_src_edit.text().strip()
        dst = self.clone_dst_edit.text().strip()
        if not src or not dst:
            QMessageBox.warning(self, "欄位未填寫", "請填寫共用資料夾路徑與本機下載目標資料夾。")
            return
        if self.on_shared_used:
            self.on_shared_used(src)
        res = self.git.clone_shared_repo(src, dst)
        self._show_result(res, repo_to_open=dst if res.ok else "")

    def _build_reconnect_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(14)

        desc = QLabel(
            "【給電腦裡已經有原本專案的人使用】\n"
            "不重新下載，直接把現有專案改連到團隊共用資料夾：\n"
            "• 原本的 origin（Azure DevOps）會改名保留為「azure」\n"
            "• 共用資料夾會設為新的「origin」，平常 Pull / Push 直接同步給團隊！"
        )
        desc.setObjectName("MutedLabel")
        desc.setWordWrap(True)
        v.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(10)

        self.recon_local_edit = QLineEdit(self.current_repo)
        r1 = QHBoxLayout()
        r1.addWidget(self.recon_local_edit, 1)
        b1 = QPushButton("瀏覽...")
        b1.clicked.connect(lambda: self._pick_dir(self.recon_local_edit, "選擇本機現有專案"))
        r1.addWidget(b1)
        form.addRow("本機專案路徑：", r1)

        self.recon_shared_edit = QLineEdit(self.last_shared_dir)
        self.recon_shared_edit.setPlaceholderText(r"例如：\\192.168.1.10\GitShare\MyApp.git")
        r2 = QHBoxLayout()
        r2.addWidget(self.recon_shared_edit, 1)
        b2 = QPushButton("瀏覽...")
        b2.clicked.connect(lambda: self._pick_dir(self.recon_shared_edit, "選擇共用 .git 路徑"))
        r2.addWidget(b2)
        form.addRow("共用 .git 路徑：", r2)

        v.addLayout(form)

        run_btn = QPushButton(" 改連共用資料夾並保留 Azure")
        run_btn.setObjectName("PrimaryBtn")
        run_btn.setIcon(make_icon("branch", "#ffffff", 15))
        run_btn.setMinimumHeight(40)
        run_btn.clicked.connect(self._do_reconnect)
        v.addWidget(run_btn)
        v.addStretch()
        return w

    def _do_reconnect(self) -> None:
        local = self.recon_local_edit.text().strip()
        shared = self.recon_shared_edit.text().strip()
        if not local or not shared:
            QMessageBox.warning(self, "欄位未填寫", "請填寫本機專案路徑與共用資料夾路徑。")
            return
        if self.on_shared_used:
            self.on_shared_used(shared)
        res = self.git.connect_existing_to_shared(local, shared)
        self._show_result(res, repo_to_open=local if res.ok else "")

    def _build_fix_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(12)

        g_safe = QGroupBox("1. 修復 Windows 共用資料夾權限錯誤 (dubious ownership)")
        gl1 = QVBoxLayout(g_safe)
        gl1.setSpacing(8)
        row_s = QHBoxLayout()
        self.safe_path_edit = QLineEdit(self.last_shared_dir)
        self.safe_path_edit.setPlaceholderText(r"貼上共用資料夾路徑，例如 \\192.168.1.10\GitShare\MyApp.git")
        row_s.addWidget(self.safe_path_edit, 1)
        b_safe_browse = QPushButton("瀏覽...")
        b_safe_browse.clicked.connect(lambda: self._pick_dir(self.safe_path_edit, "選擇要加入信任的資料夾"))
        row_s.addWidget(b_safe_browse)
        b_safe_add = QPushButton("加入信任路徑")
        b_safe_add.setObjectName("PrimaryBtn")
        b_safe_add.clicked.connect(self._do_add_safe)
        row_s.addWidget(b_safe_add)
        gl1.addLayout(row_s)

        b_safe_all = QPushButton("萬用修復：將 safe.directory 設為 *（信任內網所有資料夾）")
        b_safe_all.clicked.connect(self._do_add_safe_wildcard)
        gl1.addWidget(b_safe_all)
        v.addWidget(g_safe)

        g_user = QGroupBox("2. 設定 Git 使用者身分（Commit 簽名用）")
        cur_name, cur_email = self.git.get_user_identity(self.current_repo or None)
        gl2 = QFormLayout(g_user)
        gl2.setSpacing(8)
        self.user_name_edit = QLineEdit(cur_name)
        self.user_name_edit.setPlaceholderText("例如：Wang Xiaoming")
        self.user_email_edit = QLineEdit(cur_email)
        self.user_email_edit.setPlaceholderText("例如：xiaoming@company.com")
        gl2.addRow("姓名 (user.name)：", self.user_name_edit)
        gl2.addRow("信箱 (user.email)：", self.user_email_edit)
        b_save_user = QPushButton(" 儲存全域 Git 使用者設定")
        b_save_user.setObjectName("SuccessBtn")
        b_save_user.setIcon(make_icon("check", "#ffffff", 15))
        b_save_user.clicked.connect(self._do_save_user)
        gl2.addRow("", b_save_user)
        v.addWidget(g_user)

        v.addStretch()
        return w

    def _do_add_safe(self) -> None:
        path = self.safe_path_edit.text().strip()
        if not path:
            QMessageBox.warning(self, "未填寫路徑", "請先輸入共用資料夾路徑。")
            return
        res = self.git.add_safe_directory(path)
        self._show_result(res)

    def _do_add_safe_wildcard(self) -> None:
        ans = QMessageBox.question(
            self,
            "確認設定 safe.directory = *",
            "這會讓這台電腦的 Git 信任所有資料夾（包含內網所有共享路徑），\n"
            "適合公司信任的內網環境。確定要設定嗎？",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        res = self.git.run(["config", "--global", "--add", "safe.directory", "*"])
        self._show_result(res)

    def _do_save_user(self) -> None:
        name = self.user_name_edit.text().strip()
        email = self.user_email_edit.text().strip()
        if not name or not email:
            QMessageBox.warning(self, "資料不完整", "請填寫姓名與 Email。")
            return
        res = self.git.set_user_identity(name, email, global_scope=True)
        self._show_result(res)


class AzureSyncDialog(QDialog):
    """Dedicated dialog for syncing between Team Shared Repo (origin) and Azure DevOps (azure)."""

    def __init__(
        self,
        git_service: GitService,
        repo_path: str,
        current_branch: str,
        local_branches: list[str],
        theme: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.git = git_service
        self.repo_path = repo_path
        self.theme = theme
        self.did_sync = False
        t = get_tokens(theme)

        self.setWindowTitle("同步 Azure DevOps")
        self.setWindowIcon(make_app_icon())
        self.resize(680, 520)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(
            _make_dialog_header(
                "cloud",
                t["azure"],
                "Azure DevOps 雙向同步",
                "可連上 Azure DevOps 的成員可使用此介面，將團隊共用資料夾的最新進度推回 Azure 或從 Azure 拉回。",
            )
        )

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        remotes = self.git.get_remotes(repo_path)
        origin_url = remotes.get("origin", "(尚未設定)")
        azure_url = remotes.get("azure", "")

        info_box = QGroupBox("目前遠端設定")
        form = QFormLayout(info_box)
        form.setSpacing(8)
        lbl_origin = QLabel(origin_url)
        lbl_origin.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lbl_origin.setStyleSheet(f"color: {t['primary']}; font-weight: 600;")
        form.addRow("團隊共用 (origin)：", lbl_origin)

        az_row = QHBoxLayout()
        self.azure_url_edit = QLineEdit(azure_url)
        self.azure_url_edit.setPlaceholderText("貼上原本的 Azure DevOps Git 網址（https://dev.azure.com/...）")
        az_row.addWidget(self.azure_url_edit, 1)
        save_az_btn = QPushButton("儲存網址")
        save_az_btn.clicked.connect(self._save_azure_url)
        az_row.addWidget(save_az_btn)
        form.addRow("Azure (azure)：", az_row)

        self.branch_combo = QComboBox()
        ordered = []
        for candidate in ("main", "master", current_branch):
            if candidate and candidate in local_branches and candidate not in ordered:
                ordered.append(candidate)
        for b in local_branches:
            if b not in ordered:
                ordered.append(b)
        self.branch_combo.addItems(ordered or [current_branch or "main"])
        if current_branch in ordered:
            self.branch_combo.setCurrentText(current_branch)
        form.addRow("要同步的分支：", self.branch_combo)

        layout.addWidget(info_box)

        action_row = QHBoxLayout()
        action_row.setSpacing(12)

        btn_push_az = QPushButton(" 團隊最新進度 ➔ 推回 Azure\n (Pull origin → Push azure)")
        btn_push_az.setObjectName("AzureBtn")
        btn_push_az.setIcon(make_icon("push", "#ffffff", 18))
        btn_push_az.setMinimumHeight(56)
        btn_push_az.clicked.connect(self._push_to_azure)
        action_row.addWidget(btn_push_az, 1)

        btn_pull_az = QPushButton(" 從 Azure 拉取 ➔ 同步給團隊\n (Pull azure → Push origin)")
        btn_pull_az.setIcon(make_icon("pull", t["icon_default"], 18))
        btn_pull_az.setMinimumHeight(56)
        btn_pull_az.clicked.connect(self._pull_from_azure)
        action_row.addWidget(btn_pull_az, 1)

        layout.addLayout(action_row)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont("Consolas", 9))
        layout.addWidget(self.log_box, 1)

        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("關閉")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

        root.addWidget(body, 1)
        enable_windows_titlebar_theme(self, dark=(self.theme == "dark"))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        enable_windows_titlebar_theme(self, dark=(self.theme == "dark"))

    def _save_azure_url(self) -> None:
        url = self.azure_url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "網址不可為空", "請輸入 Azure DevOps Repo 網址。")
            return
        res = self.git.set_remote_url(self.repo_path, "azure", url)
        self.log_box.appendPlainText(f"$ {res.command}\n{res.combined_output}\n")
        if res.ok:
            QMessageBox.information(self, "已儲存", "已更新 azure 遠端網址！")
        else:
            QMessageBox.warning(self, "設定失敗", res.combined_output)

    def _push_to_azure(self) -> None:
        branch = self.branch_combo.currentText().strip()
        if self.azure_url_edit.text().strip():
            self.git.set_remote_url(self.repo_path, "azure", self.azure_url_edit.text().strip())
        self.log_box.appendPlainText(f"=== 開始將分支 [{branch}] 推回 Azure DevOps ===")
        res = self.git.sync_to_azure(self.repo_path, branch=branch)
        self.log_box.appendPlainText(res.combined_output + "\n")
        if res.ok:
            self.did_sync = True
            QMessageBox.information(self, "同步成功", res.stdout.strip())
        else:
            QMessageBox.warning(self, "同步失敗", res.combined_output)

    def _pull_from_azure(self) -> None:
        branch = self.branch_combo.currentText().strip()
        if self.azure_url_edit.text().strip():
            self.git.set_remote_url(self.repo_path, "azure", self.azure_url_edit.text().strip())
        self.log_box.appendPlainText(f"=== 開始從 Azure DevOps 拉取分支 [{branch}] 並同步給團隊 ===")
        res = self.git.sync_from_azure(self.repo_path, branch=branch)
        self.log_box.appendPlainText(res.combined_output + "\n")
        if res.ok:
            self.did_sync = True
            QMessageBox.information(self, "同步成功", res.stdout.strip())
        else:
            QMessageBox.warning(self, "同步失敗", res.combined_output)


class MergeWizardDialog(QDialog):
    """Guided merge dialog for easily merging a feature branch into main (or another target)."""

    def __init__(
        self,
        local_branches: list[str],
        current_branch: str,
        default_target: str = "main",
        theme: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.theme = theme
        t = get_tokens(theme)

        self.setWindowTitle("一鍵合併分支精靈")
        self.setWindowIcon(make_app_icon())
        self.resize(540, 360)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(
            _make_dialog_header(
                "merge",
                t["success"],
                "一鍵合併分支精靈",
                "選擇開發分支與目標主幹（如 main），工具將自動切換、拉取最新進度並合併。",
            )
        )

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        self.source_combo = QComboBox()
        self.target_combo = QComboBox()

        self.source_combo.addItems(local_branches)
        self.target_combo.addItems(local_branches)

        target_choice = default_target if default_target in local_branches else (
            "master" if "master" in local_branches else current_branch
        )
        if target_choice in local_branches:
            self.target_combo.setCurrentText(target_choice)

        if current_branch != target_choice and current_branch in local_branches:
            self.source_combo.setCurrentText(current_branch)
        else:
            for b in local_branches:
                if b != target_choice:
                    self.source_combo.setCurrentText(b)
                    break

        form.addRow("來源分支（開發分支）：", self.source_combo)
        form.addRow("目標分支（主幹分支）：", self.target_combo)
        layout.addLayout(form)

        self.pull_first_chk = ModernCheckBox("合併前先從團隊共用資料夾 Pull 目標分支的最新進度（推薦）", theme=self.theme)
        self.pull_first_chk.setChecked(True)
        self.pull_first_chk.setMinimumHeight(24)
        layout.addWidget(self.pull_first_chk)

        self.push_after_chk = ModernCheckBox("若無衝突，合併成功後自動 Push 到團隊共用資料夾", theme=self.theme)
        self.push_after_chk.setChecked(True)
        self.push_after_chk.setMinimumHeight(24)
        layout.addWidget(self.push_after_chk)

        preview_card = QFrame()
        preview_card.setObjectName("Card")
        pv = QVBoxLayout(preview_card)
        pv.setContentsMargins(12, 10, 12, 10)
        self.preview_lbl = QLabel("")
        self.preview_lbl.setStyleSheet(f"color: {t['primary_soft_fg']}; font-size: 12px; font-weight: 600;")
        self.preview_lbl.setWordWrap(True)
        pv.addWidget(self.preview_lbl)
        layout.addWidget(preview_card)

        self.source_combo.currentTextChanged.connect(self._update_preview)
        self.target_combo.currentTextChanged.connect(self._update_preview)
        self.pull_first_chk.toggled.connect(self._update_preview)
        self.push_after_chk.toggled.connect(self._update_preview)
        self._update_preview()

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)
        ok_btn = QPushButton(" 開始合併")
        ok_btn.setObjectName("SuccessBtn")
        ok_btn.setIcon(make_icon("merge", "#ffffff", 15))
        ok_btn.clicked.connect(self._validate_and_accept)
        btns.addWidget(ok_btn)
        layout.addLayout(btns)

        root.addWidget(body, 1)
        enable_windows_titlebar_theme(self, dark=(self.theme == "dark"))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        enable_windows_titlebar_theme(self, dark=(self.theme == "dark"))

    def _update_preview(self) -> None:
        src = self.source_combo.currentText()
        dst = self.target_combo.currentText()
        steps = [f"1. 切換到 {dst}"]
        if self.pull_first_chk.isChecked():
            steps.append(f"2. Pull origin/{dst}")
        steps.append(f"{len(steps) + 1}. 合併 {src} 進 {dst}")
        if self.push_after_chk.isChecked():
            steps.append(f"{len(steps) + 1}. Push {dst} 到團隊共用資料夾")
        self.preview_lbl.setText("執行流程：" + " → ".join(steps))

    def _validate_and_accept(self) -> None:
        if self.source_combo.currentText() == self.target_combo.currentText():
            QMessageBox.warning(self, "分支相同", "來源分支與目標分支不能相同，請重新選擇。")
            return
        self.accept()

    def get_options(self) -> tuple[str, str, bool, bool]:
        return (
            self.source_combo.currentText(),
            self.target_combo.currentText(),
            self.pull_first_chk.isChecked(),
            self.push_after_chk.isChecked(),
        )
