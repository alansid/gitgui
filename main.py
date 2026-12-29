from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config_store import ConfigStore
from git_service import BranchInfo, CommitEntry, FileChange, GitResult, GitService, RepoStatus
from ui_theme import APP_STYLESHEET, DiffHighlighter
from ui_wizards import AzureSyncDialog, MergeWizardDialog, SetupWizardDialog


class GitWorker(QThread):
    finished_result = Signal(object)

    def __init__(self, fn: Callable[[], object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:
            result = GitResult(False, "internal", "", str(exc), -1)
        self.finished_result.emit(result)


class TeamGitWindow(QMainWindow):
    log_signal = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("TeamGit — 三人團隊共用資料夾 Git 工具")
        self.resize(1240, 820)
        self.setMinimumSize(960, 640)

        self.config = ConfigStore()
        self.git = GitService(log_callback=self._threadsafe_log)
        self.log_signal.connect(self._append_console_log)

        self.current_repo: str = ""
        self.current_status: RepoStatus | None = None
        self.local_branches: list[BranchInfo] = []
        self.remote_branches: list[BranchInfo] = []
        self.log_entries: list[CommitEntry] = []
        self._active_worker: GitWorker | None = None
        self._suppress_repo_combo = False

        self._build_ui()
        self._setup_shortcuts()
        self._check_environment_and_load()

    def _threadsafe_log(self, text: str) -> None:
        self.log_signal.emit(text)

    def _append_console_log(self, text: str) -> None:
        self.console_box.appendPlainText(text)
        sb = self.console_box.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Top Toolbar
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(12, 10, 12, 10)
        top_layout.setSpacing(8)

        title_lbl = QLabel("TeamGit")
        title_lbl.setObjectName("TitleLabel")
        top_layout.addWidget(title_lbl)

        self.repo_combo = QComboBox()
        self.repo_combo.setMinimumWidth(260)
        self.repo_combo.setMaximumWidth(420)
        self.repo_combo.currentIndexChanged.connect(self._on_repo_combo_changed)
        top_layout.addWidget(self.repo_combo, 1)

        btn_open = QPushButton("📂 開啟專案")
        btn_open.setToolTip("選擇本機已有的 Git 專案資料夾")
        btn_open.clicked.connect(self._open_repo_dialog)
        top_layout.addWidget(btn_open)

        btn_wizard = QPushButton("🧭 連線精靈")
        btn_wizard.setToolTip("建立共用資料夾 Repo、下載專案、改連共用資料夾、修復權限")
        btn_wizard.clicked.connect(self._open_setup_wizard)
        top_layout.addWidget(btn_wizard)

        top_layout.addSpacing(8)

        self.branch_badge = QLabel("未開啟專案")
        self.branch_badge.setObjectName("BranchBadge")
        top_layout.addWidget(self.branch_badge)

        self.sync_badge = QLabel("")
        self.sync_badge.setObjectName("SyncBadge")
        self.sync_badge.hide()
        top_layout.addWidget(self.sync_badge)

        top_layout.addStretch()

        self.btn_pull = QPushButton("⬇️ 拉取 (Pull)")
        self.btn_pull.setObjectName("PrimaryBtn")
        self.btn_pull.clicked.connect(self._do_pull)
        top_layout.addWidget(self.btn_pull)

        self.btn_push = QPushButton("⬆️ 推送 (Push)")
        self.btn_push.setObjectName("PrimaryBtn")
        self.btn_push.clicked.connect(self._do_push)
        top_layout.addWidget(self.btn_push)

        self.btn_azure = QPushButton("☁️ 同步 Azure")
        self.btn_azure.setObjectName("AzureBtn")
        self.btn_azure.clicked.connect(self._open_azure_sync)
        top_layout.addWidget(self.btn_azure)

        self.btn_refresh = QPushButton("🔄")
        self.btn_refresh.setToolTip("重新整理 (F5)")
        self.btn_refresh.setFixedWidth(36)
        self.btn_refresh.clicked.connect(self.refresh_all)
        top_layout.addWidget(self.btn_refresh)

        root.addWidget(top_bar)

        # 2. Main Body Container
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(12, 10, 12, 8)
        body_layout.setSpacing(8)

        # Remote Info Ribbon
        self.remote_info_lbl = QLabel("請點選「📂 開啟專案」或「🧭 連線精靈」開始使用。")
        self.remote_info_lbl.setObjectName("MutedLabel")
        self.remote_info_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body_layout.addWidget(self.remote_info_lbl)

        # Merge Conflict Banner (hidden unless merging)
        self.conflict_banner = QFrame()
        self.conflict_banner.setObjectName("ConflictBanner")
        cb_layout = QHBoxLayout(self.conflict_banner)
        cb_layout.setContentsMargins(12, 8, 12, 8)
        self.conflict_lbl = QLabel("⚠️ 目前處於合併衝突狀態！")
        self.conflict_lbl.setWordWrap(True)
        cb_layout.addWidget(self.conflict_lbl, 1)

        btn_abort_merge = QPushButton("❌ 取消合併 (Abort)")
        btn_abort_merge.setObjectName("DangerBtn")
        btn_abort_merge.clicked.connect(self._do_abort_merge)
        cb_layout.addWidget(btn_abort_merge)
        self.conflict_banner.hide()
        body_layout.addWidget(self.conflict_banner)

        # Main Tabs + Collapsible Log Console
        self.main_splitter = QSplitter(Qt.Orientation.Vertical)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_changes_tab(), "📝 變更與提交 (0)")
        self.tabs.addTab(self._build_branches_tab(), "🌿 分支與合併")
        self.tabs.addTab(self._build_history_tab(), "📜 提交歷史")
        self.main_splitter.addWidget(self.tabs)

        # Collapsible Console Frame
        self.console_frame = QFrame()
        self.console_frame.setObjectName("Card")
        cf_layout = QVBoxLayout(self.console_frame)
        cf_layout.setContentsMargins(8, 6, 8, 6)
        cf_layout.setSpacing(4)
        ch_row = QHBoxLayout()
        ch_row.addWidget(QLabel("🖥️ Git 指令執行紀錄"))
        ch_row.addStretch()
        btn_clear_log = QPushButton("清除紀錄")
        btn_clear_log.clicked.connect(lambda: self.console_box.clear())
        ch_row.addWidget(btn_clear_log)
        cf_layout.addLayout(ch_row)

        self.console_box = QPlainTextEdit()
        self.console_box.setReadOnly(True)
        self.console_box.setFont(QFont("Consolas", 9))
        cf_layout.addWidget(self.console_box)
        self.console_frame.hide()
        self.main_splitter.addWidget(self.console_frame)

        self.main_splitter.setStretchFactor(0, 5)
        self.main_splitter.setStretchFactor(1, 1)
        body_layout.addWidget(self.main_splitter, 1)

        root.addWidget(body, 1)

        # 3. Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_msg = QLabel("就緒")
        self.status_bar.addWidget(self.status_msg, 1)

        self.btn_toggle_console = QPushButton("🖥️ 指令紀錄 ▲")
        self.btn_toggle_console.setFlat(True)
        self.btn_toggle_console.clicked.connect(self._toggle_console)
        self.status_bar.addPermanentWidget(self.btn_toggle_console)

        self._set_repo_controls_enabled(False)

    # --- Tab 1: Changes & Commit ---
    def _build_changes_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(8, 8, 8, 8)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Pane: File list + Commit box
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 4, 0)
        lv.setSpacing(6)

        hdr = QHBoxLayout()
        self.changes_count_lbl = QLabel("變更檔案 (0)")
        self.changes_count_lbl.setStyleSheet("font-weight: 600;")
        hdr.addWidget(self.changes_count_lbl)
        hdr.addStretch()

        btn_sel_all = QPushButton("全選")
        btn_sel_all.clicked.connect(lambda: self._check_all_changes(True))
        hdr.addWidget(btn_sel_all)

        btn_sel_none = QPushButton("取消全選")
        btn_sel_none.clicked.connect(lambda: self._check_all_changes(False))
        hdr.addWidget(btn_sel_none)
        lv.addLayout(hdr)

        self.changes_list = QListWidget()
        self.changes_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.changes_list.customContextMenuRequested.connect(self._show_file_context_menu)
        self.changes_list.currentItemChanged.connect(self._on_change_selected)
        lv.addWidget(self.changes_list, 1)

        # Commit section
        commit_card = QFrame()
        commit_card.setObjectName("Card")
        cv = QVBoxLayout(commit_card)
        cv.setContentsMargins(10, 10, 10, 10)
        cv.setSpacing(8)

        cv.addWidget(QLabel("提交說明（Commit Message）："))
        self.commit_msg_edit = QPlainTextEdit()
        self.commit_msg_edit.setPlaceholderText("輸入這次修改了什麼（例如：修正登入頁面按鈕樣式）...\n快捷鍵：Ctrl+Enter 提交")
        self.commit_msg_edit.setMaximumHeight(92)
        cv.addWidget(self.commit_msg_edit)

        c_btns = QHBoxLayout()
        self.btn_commit_only = QPushButton("✅ 僅提交 (Commit)")
        self.btn_commit_only.setMinimumHeight(34)
        self.btn_commit_only.clicked.connect(lambda: self._do_commit(push_after=False))
        c_btns.addWidget(self.btn_commit_only, 1)

        self.btn_commit_push = QPushButton("🚀 提交並推送 (Commit & Push)")
        self.btn_commit_push.setObjectName("SuccessBtn")
        self.btn_commit_push.setMinimumHeight(34)
        self.btn_commit_push.clicked.connect(lambda: self._do_commit(push_after=True))
        c_btns.addWidget(self.btn_commit_push, 2)
        cv.addLayout(c_btns)

        lv.addWidget(commit_card)
        splitter.addWidget(left)

        # Right Pane: Diff viewer
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 0, 0, 0)
        rv.setSpacing(6)

        dh = QHBoxLayout()
        self.diff_file_lbl = QLabel("請點選左側檔案查看程式碼差異 (Diff)")
        self.diff_file_lbl.setStyleSheet("font-weight: 600;")
        dh.addWidget(self.diff_file_lbl, 1)

        self.btn_open_file = QPushButton("✏️ 開啟編輯")
        self.btn_open_file.clicked.connect(self._open_selected_file)
        dh.addWidget(self.btn_open_file)

        self.btn_discard_file = QPushButton("↩️ 還原變更")
        self.btn_discard_file.setObjectName("DangerBtn")
        self.btn_discard_file.clicked.connect(self._discard_selected_file)
        dh.addWidget(self.btn_discard_file)
        rv.addLayout(dh)

        self.diff_viewer = QPlainTextEdit()
        self.diff_viewer.setReadOnly(True)
        self.diff_viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.diff_viewer.setFont(QFont("Consolas", 10))
        self._diff_highlighter = DiffHighlighter(self.diff_viewer.document())
        rv.addWidget(self.diff_viewer, 1)

        splitter.addWidget(right)
        splitter.setSizes([410, 760])
        layout.addWidget(splitter, 1)
        return w

    # --- Tab 2: Branches & Merge ---
    def _build_branches_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(8)

        bar = QHBoxLayout()
        self.btn_new_branch = QPushButton("➕ 建立新分支")
        self.btn_new_branch.setObjectName("PrimaryBtn")
        self.btn_new_branch.clicked.connect(self._do_create_branch)
        bar.addWidget(self.btn_new_branch)

        self.btn_merge_wizard = QPushButton("🔀 一鍵合併回 main")
        self.btn_merge_wizard.setObjectName("SuccessBtn")
        self.btn_merge_wizard.clicked.connect(self._open_merge_wizard)
        bar.addWidget(self.btn_merge_wizard)

        bar.addSpacing(12)

        self.btn_stash = QPushButton("📦 暫存目前修改 (Stash)")
        self.btn_stash.clicked.connect(self._do_stash_push)
        bar.addWidget(self.btn_stash)

        self.btn_stash_pop = QPushButton("📤 取回暫存 (Stash Pop)")
        self.btn_stash_pop.clicked.connect(self._do_stash_pop)
        bar.addWidget(self.btn_stash_pop)

        bar.addStretch()

        self.btn_fetch = QPushButton("🔄 抓取遠端分支 (Fetch)")
        self.btn_fetch.clicked.connect(self._do_fetch)
        bar.addWidget(self.btn_fetch)
        v.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)

        # Local branches
        local_box = QWidget()
        lv = QVBoxLayout(local_box)
        lv.setContentsMargins(0, 0, 0, 0)
        lh = QHBoxLayout()
        lh.addWidget(QLabel("本機分支（點兩下可快速切換）"))
        lh.addStretch()
        btn_co = QPushButton("切換到此分支")
        btn_co.clicked.connect(self._checkout_selected_local)
        lh.addWidget(btn_co)
        btn_m = QPushButton("合併到目前分支")
        btn_m.clicked.connect(self._merge_selected_local)
        lh.addWidget(btn_m)
        btn_del = QPushButton("刪除分支")
        btn_del.setObjectName("DangerBtn")
        btn_del.clicked.connect(self._delete_selected_local)
        lh.addWidget(btn_del)
        lv.addLayout(lh)

        self.local_branch_table = QTableWidget(0, 5)
        self.local_branch_table.setHorizontalHeaderLabels(["分支名稱", "狀態", "追蹤遠端", "Hash", "最新提交訊息"])
        self.local_branch_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.local_branch_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.local_branch_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.local_branch_table.verticalHeader().setVisible(False)
        self.local_branch_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.local_branch_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.local_branch_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.local_branch_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.local_branch_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.local_branch_table.cellDoubleClicked.connect(lambda r, c: self._checkout_selected_local())
        lv.addWidget(self.local_branch_table, 1)
        splitter.addWidget(local_box)

        # Remote branches
        remote_box = QWidget()
        rv = QVBoxLayout(remote_box)
        rv.setContentsMargins(0, 4, 0, 0)
        rh = QHBoxLayout()
        rh.addWidget(QLabel("遠端分支（團隊共用資料夾 / Azure）"))
        rh.addStretch()
        btn_rco = QPushButton("📥 拉取並切換到此遠端分支")
        btn_rco.setObjectName("PrimaryBtn")
        btn_rco.clicked.connect(self._checkout_selected_remote)
        rh.addWidget(btn_rco)
        rv.addLayout(rh)

        self.remote_branch_table = QTableWidget(0, 3)
        self.remote_branch_table.setHorizontalHeaderLabels(["遠端分支名稱", "Hash", "最新提交訊息"])
        self.remote_branch_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.remote_branch_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.remote_branch_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.remote_branch_table.verticalHeader().setVisible(False)
        self.remote_branch_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.remote_branch_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.remote_branch_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        rv.addWidget(self.remote_branch_table, 1)
        splitter.addWidget(remote_box)

        splitter.setSizes([340, 220])
        v.addWidget(splitter, 1)
        return w

    # --- Tab 3: Commit History ---
    def _build_history_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(8)

        bar = QHBoxLayout()
        self.log_search_edit = QLineEdit()
        self.log_search_edit.setPlaceholderText("🔍 搜尋提交訊息關鍵字...")
        self.log_search_edit.returnPressed.connect(self._refresh_history)
        bar.addWidget(self.log_search_edit, 1)

        self.log_limit_combo = QComboBox()
        self.log_limit_combo.addItems(["最近 60 筆", "最近 150 筆", "最近 300 筆"])
        self.log_limit_combo.currentIndexChanged.connect(self._refresh_history)
        bar.addWidget(self.log_limit_combo)

        btn_search = QPushButton("搜尋 / 重新整理")
        btn_search.clicked.connect(self._refresh_history)
        bar.addWidget(btn_search)
        v.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)

        self.history_table = QTableWidget(0, 6)
        self.history_table.setHorizontalHeaderLabels(["分支圖", "Hash", "分支 / 標籤", "提交訊息", "作者", "時間"])
        self.history_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.history_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.history_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.currentCellChanged.connect(self._on_commit_selected)
        splitter.addWidget(self.history_table)

        self.commit_detail_viewer = QPlainTextEdit()
        self.commit_detail_viewer.setReadOnly(True)
        self.commit_detail_viewer.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.commit_detail_viewer.setFont(QFont("Consolas", 10))
        self._history_highlighter = DiffHighlighter(self.commit_detail_viewer.document())
        splitter.addWidget(self.commit_detail_viewer)

        splitter.setSizes([340, 260])
        v.addWidget(splitter, 1)
        return w

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("F5"), self, self.refresh_all)
        sc_commit = QShortcut(QKeySequence("Ctrl+Return"), self.commit_msg_edit)
        sc_commit.activated.connect(lambda: self._do_commit(push_after=False))

    def _toggle_console(self) -> None:
        visible = not self.console_frame.isVisible()
        self.console_frame.setVisible(visible)
        self.btn_toggle_console.setText("🖥️ 指令紀錄 ▼" if visible else "🖥️ 指令紀錄 ▲")

    def _set_repo_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self.btn_pull,
            self.btn_push,
            self.btn_azure,
            self.btn_refresh,
            self.btn_commit_only,
            self.btn_commit_push,
            self.btn_open_file,
            self.btn_discard_file,
            self.btn_new_branch,
            self.btn_merge_wizard,
            self.btn_stash,
            self.btn_stash_pop,
            self.btn_fetch,
        ):
            widget.setEnabled(enabled)

    # ------------------------------------------------------------------
    # Startup & Repo Loading
    # ------------------------------------------------------------------
    def _check_environment_and_load(self) -> None:
        ok, ver = self.git.check_git_installed()
        if not ok:
            QMessageBox.critical(
                self,
                "找不到 Git",
                f"電腦尚未安裝 Git 或不在 PATH 中：\n{ver}\n\n請先安裝 Git for Windows (https://git-scm.com/download/win)。",
            )
            self.status_msg.setText("❌ 找不到 Git")
            return

        self.status_msg.setText(f"就緒（{ver}）")
        self._populate_repo_combo()

        last = self.config.get_last_repo()
        if last and self.git.is_git_repo(last):
            self.load_repo(last)

    def _populate_repo_combo(self) -> None:
        self._suppress_repo_combo = True
        self.repo_combo.clear()
        recents = self.config.get_recent_repos()
        if not recents:
            self.repo_combo.addItem("（尚未開啟專案）", "")
        else:
            for r in recents:
                self.repo_combo.addItem(f"{Path(r).name}  ({r})", r)
        if self.current_repo:
            for i in range(self.repo_combo.count()):
                if os.path.normcase(self.repo_combo.itemData(i) or "") == os.path.normcase(self.current_repo):
                    self.repo_combo.setCurrentIndex(i)
                    break
        self._suppress_repo_combo = False

    def _on_repo_combo_changed(self, index: int) -> None:
        if self._suppress_repo_combo or index < 0:
            return
        path = self.repo_combo.itemData(index)
        if path and os.path.normcase(path) != os.path.normcase(self.current_repo):
            self.load_repo(path)

    def _open_repo_dialog(self) -> None:
        start = self.current_repo or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "選擇本機 Git 專案資料夾", start)
        if not chosen:
            return
        if not self.git.is_git_repo(chosen):
            # Check if dubious ownership blocked detection
            probe = self.git.run(["status"], cwd=chosen, quiet=True)
            if "dubious ownership" in probe.stderr.lower():
                ans = QMessageBox.question(
                    self,
                    "需要加入信任資料夾",
                    "偵測到 Windows 權限限制 (dubious ownership)，是否立即自動加入 Git 信任名單並開啟？",
                )
                if ans == QMessageBox.StandardButton.Yes:
                    self.git.auto_fix_dubious_ownership(probe.stderr, chosen)
            if not self.git.is_git_repo(chosen):
                QMessageBox.warning(
                    self,
                    "不是 Git 專案",
                    f"此資料夾不是 Git 專案：\n{chosen}\n\n若要從共用資料夾下載專案，請按上方「🧭 連線精靈」。",
                )
                return
        root = self.git.get_repo_root(chosen)
        self.load_repo(root)

    def load_repo(self, repo_path: str) -> None:
        if not self.git.is_git_repo(repo_path):
            QMessageBox.warning(self, "無法開啟專案", f"路徑不存在或不是有效的 Git 專案：\n{repo_path}")
            self.config.remove_recent_repo(repo_path)
            self._populate_repo_combo()
            return

        self.current_repo = self.git.get_repo_root(repo_path)
        self.config.add_recent_repo(self.current_repo)
        self._populate_repo_combo()
        self._set_repo_controls_enabled(True)
        self.setWindowTitle(f"TeamGit — {Path(self.current_repo).name}")
        self.refresh_all()

    # ------------------------------------------------------------------
    # Refresh Data
    # ------------------------------------------------------------------
    def refresh_all(self) -> None:
        if not self.current_repo:
            return
        self._refresh_status_and_changes()
        self._refresh_branches()
        self._refresh_history()
        self.status_msg.setText(f"已更新：{self.current_repo}")

    def _refresh_status_and_changes(self) -> None:
        status = self.git.get_status(self.current_repo)
        self.current_status = status

        self.branch_badge.setText(f"🌿 {status.branch or '(無分支)'}")

        # Sync status badge
        if status.upstream:
            parts = []
            if status.ahead:
                parts.append(f"↑{status.ahead} 待推")
            if status.behind:
                parts.append(f"↓{status.behind} 待拉")
            self.sync_badge.setText(" ".join(parts) if parts else "✅ 已同步")
            self.sync_badge.show()
        else:
            self.sync_badge.setText("本機分支")
            self.sync_badge.show()

        # Remote ribbon
        origin_url = status.remotes.get("origin", "（尚未設定）")
        azure_url = status.remotes.get("azure", "（未設定）")
        self.remote_info_lbl.setText(f"📁 團隊共用 (origin): {origin_url}    |    ☁️ Azure (azure): {azure_url}")

        # Conflict banner
        if status.is_merging:
            c_count = len(status.conflicted_files)
            if c_count > 0:
                self.conflict_lbl.setText(
                    f"⚠️ 合併衝突中（還有 {c_count} 個衝突檔案）：請點選下方標記「衝突」的檔案開啟解決衝突標記，存檔後勾選並提交即可完成合併。"
                )
            else:
                self.conflict_lbl.setText(
                    "ℹ️ 合併衝突已全部解決！請在下方輸入合併提交訊息並按「提交並推送」完成合併。"
                )
            self.conflict_banner.show()
            if not self.commit_msg_edit.toPlainText().strip():
                self.commit_msg_edit.setPlainText(f"Merge conflicts resolved on {status.branch}")
        else:
            self.conflict_banner.hide()

        # Populate changes list preserving previously selected path
        prev_path = ""
        cur_item = self.changes_list.currentItem()
        if cur_item:
            prev_change: FileChange = cur_item.data(Qt.ItemDataRole.UserRole)
            if prev_change:
                prev_path = prev_change.path

        self.changes_list.clear()
        color_map = {
            "衝突": QColor("#f2cc60"),
            "修改": QColor("#e3b341"),
            "新增": QColor("#7ee787"),
            "未追蹤": QColor("#56d364"),
            "刪除": QColor("#ff7b72"),
            "改名": QColor("#79c0ff"),
        }

        reselect_row = 0
        for idx, ch in enumerate(status.changes):
            label = f"[{ch.status_label}]  {ch.path}"
            if ch.orig_path:
                label += f"  (原：{ch.orig_path})"
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, ch)
            item.setForeground(color_map.get(ch.status_label, QColor("#e6edf3")))
            self.changes_list.addItem(item)
            if ch.path == prev_path:
                reselect_row = idx

        count = len(status.changes)
        self.changes_count_lbl.setText(f"變更檔案 ({count})")
        self.tabs.setTabText(0, f"📝 變更與提交 ({count})")

        if count > 0:
            self.changes_list.setCurrentRow(reselect_row)
        else:
            self.diff_file_lbl.setText("✨ 目前工作區很乾淨，沒有未提交的變更！")
            self.diff_viewer.setPlainText("")

    def _refresh_branches(self) -> None:
        local_b, remote_b = self.git.get_branches(self.current_repo)
        self.local_branches = local_b
        self.remote_branches = remote_b

        self.local_branch_table.setRowCount(len(local_b))
        for r, b in enumerate(local_b):
            name_item = QTableWidgetItem(b.name)
            if b.is_current:
                f = name_item.font()
                f.setBold(True)
                name_item.setFont(f)
                name_item.setForeground(QColor("#79c0ff"))
            self.local_branch_table.setItem(r, 0, name_item)
            self.local_branch_table.setItem(r, 1, QTableWidgetItem("● 目前使用" if b.is_current else ""))
            self.local_branch_table.setItem(r, 2, QTableWidgetItem(b.upstream))
            self.local_branch_table.setItem(r, 3, QTableWidgetItem(b.commit_hash))
            self.local_branch_table.setItem(r, 4, QTableWidgetItem(b.subject))

        self.remote_branch_table.setRowCount(len(remote_b))
        for r, b in enumerate(remote_b):
            self.remote_branch_table.setItem(r, 0, QTableWidgetItem(b.name))
            self.remote_branch_table.setItem(r, 1, QTableWidgetItem(b.commit_hash))
            self.remote_branch_table.setItem(r, 2, QTableWidgetItem(b.subject))

    def _refresh_history(self) -> None:
        if not self.current_repo:
            return
        limits = [60, 150, 300]
        limit = limits[max(0, self.log_limit_combo.currentIndex())]
        search = self.log_search_edit.text().strip()
        entries = self.git.get_log(self.current_repo, limit=limit, search=search)
        self.log_entries = entries

        mono = QFont("Consolas", 10)
        self.history_table.setRowCount(len(entries))
        for r, e in enumerate(entries):
            g_item = QTableWidgetItem(e.graph)
            g_item.setFont(mono)
            g_item.setForeground(QColor("#58a6ff"))
            self.history_table.setItem(r, 0, g_item)

            h_item = QTableWidgetItem(e.short_hash)
            h_item.setFont(mono)
            h_item.setForeground(QColor("#d2a8ff"))
            self.history_table.setItem(r, 1, h_item)

            ref_item = QTableWidgetItem(e.refs)
            if e.refs:
                ref_item.setForeground(QColor("#7ee787"))
            self.history_table.setItem(r, 2, ref_item)

            self.history_table.setItem(r, 3, QTableWidgetItem(e.subject))
            self.history_table.setItem(r, 4, QTableWidgetItem(e.author))
            self.history_table.setItem(r, 5, QTableWidgetItem(e.rel_date))

        if entries:
            self.history_table.selectRow(0)
        else:
            self.commit_detail_viewer.setPlainText("（查無提交紀錄）")

    # ------------------------------------------------------------------
    # Selection & Diff Viewers
    # ------------------------------------------------------------------
    def _on_change_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None) -> None:
        if not current or not self.current_repo:
            return
        ch: FileChange = current.data(Qt.ItemDataRole.UserRole)
        if not ch:
            return
        self.diff_file_lbl.setText(f"[{ch.status_label}]  {ch.path}")
        diff_text = self.git.get_file_diff(self.current_repo, ch)
        self.diff_viewer.setPlainText(diff_text)

    def _on_commit_selected(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        if row < 0 or row >= len(self.log_entries) or not self.current_repo:
            return
        entry = self.log_entries[row]
        details = self.git.get_commit_details(self.current_repo, entry.full_hash)
        self.commit_detail_viewer.setPlainText(details)

    def _check_all_changes(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.changes_list.count()):
            self.changes_list.item(i).setCheckState(state)

    def _get_checked_files(self) -> list[str]:
        files: list[str] = []
        for i in range(self.changes_list.count()):
            item = self.changes_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                ch: FileChange = item.data(Qt.ItemDataRole.UserRole)
                if ch:
                    files.append(ch.path)
        return files

    def _get_selected_change(self) -> FileChange | None:
        item = self.changes_list.currentItem()
        if not item:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _show_file_context_menu(self, pos) -> None:
        ch = self._get_selected_change()
        if not ch:
            return
        menu = QMenu(self)
        act_open = QAction("✏️ 開啟檔案編輯", self)
        act_open.triggered.connect(self._open_selected_file)
        menu.addAction(act_open)

        act_explorer = QAction("📁 在檔案總管中顯示", self)
        act_explorer.triggered.connect(self._reveal_selected_file)
        menu.addAction(act_explorer)

        act_copy = QAction("📋 複製相對路徑", self)
        act_copy.triggered.connect(lambda: QApplication.clipboard().setText(ch.path))
        menu.addAction(act_copy)

        menu.addSeparator()
        act_discard = QAction("↩️ 還原此檔案變更 (Discard)", self)
        act_discard.triggered.connect(self._discard_selected_file)
        menu.addAction(act_discard)

        menu.exec(self.changes_list.mapToGlobal(pos))

    def _open_selected_file(self) -> None:
        ch = self._get_selected_change()
        if not ch or not self.current_repo:
            return
        full_path = os.path.join(self.current_repo, ch.path)
        if not os.path.exists(full_path):
            QMessageBox.information(self, "檔案不存在", f"檔案已被刪除：\n{full_path}")
            return
        code_exe = shutil.which("code")
        try:
            if code_exe:
                subprocess.Popen([code_exe, full_path], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                os.startfile(full_path)
        except Exception as exc:
            QMessageBox.warning(self, "開啟失敗", str(exc))

    def _reveal_selected_file(self) -> None:
        ch = self._get_selected_change()
        if not ch or not self.current_repo:
            return
        full_path = os.path.normpath(os.path.join(self.current_repo, ch.path))
        if os.path.exists(full_path):
            subprocess.Popen(["explorer", "/select,", full_path])
        else:
            subprocess.Popen(["explorer", self.current_repo])

    # ------------------------------------------------------------------
    # Async Worker Execution
    # ------------------------------------------------------------------
    def _run_async(
        self,
        busy_text: str,
        fn: Callable[[], GitResult],
        on_done: Callable[[GitResult], None] | None = None,
        success_popup: str | None = None,
    ) -> None:
        if self._active_worker and self._active_worker.isRunning():
            QMessageBox.information(self, "執行中", "目前已有 Git 指令正在執行，請稍候完成。")
            return

        self.status_msg.setText(f"⏳ {busy_text}...")
        self._set_repo_controls_enabled(False)

        worker = GitWorker(fn, self)
        self._active_worker = worker

        def _handle(res: GitResult) -> None:
            self._set_repo_controls_enabled(bool(self.current_repo))
            self._active_worker = None
            self.refresh_all()

            if on_done:
                on_done(res)
                return

            if res.ok:
                self.status_msg.setText(f"✅ {busy_text} 完成")
                if success_popup:
                    QMessageBox.information(self, "完成", success_popup)
            else:
                self.status_msg.setText(f"❌ {busy_text} 失敗")
                self._handle_git_failure(busy_text, res)

        worker.finished_result.connect(_handle)
        worker.start()

    def _handle_git_failure(self, title: str, res: GitResult) -> None:
        if "dubious ownership" in res.stderr.lower():
            ans = QMessageBox.question(
                self,
                "偵測到 Windows 權限阻擋",
                f"{res.combined_output}\n\n是否要立即自動執行 safe.directory 權限修復？",
            )
            if ans == QMessageBox.StandardButton.Yes:
                fix = self.git.auto_fix_dubious_ownership(res.stderr, self.current_repo)
                if fix.ok:
                    QMessageBox.information(self, "修復完成", "已加入安全路徑，請再按一次剛剛的操作！")
                    return
        QMessageBox.warning(self, f"{title} 失敗", res.combined_output or "指令執行失敗，請展開下方指令紀錄檢視。")

    # ------------------------------------------------------------------
    # Git Actions
    # ------------------------------------------------------------------
    def _ensure_identity_before_commit(self) -> bool:
        name, email = self.git.get_user_identity(self.current_repo)
        if name and email:
            return True
        ans = QMessageBox.question(
            self,
            "尚未設定 Git 使用者資料",
            "這台電腦還沒設定 Git 姓名與 Email，無法建立 Commit。\n是否現在開啟設定視窗填寫？",
        )
        if ans == QMessageBox.StandardButton.Yes:
            dlg = SetupWizardDialog(
                self.git,
                current_repo=self.current_repo,
                last_shared_dir=self.config.get_last_shared_dir(),
                parent=self,
            )
            dlg.tabs.setCurrentIndex(3)
            dlg.exec()
            name, email = self.git.get_user_identity(self.current_repo)
            return bool(name and email)
        return False

    def _do_pull(self) -> None:
        if not self.current_repo:
            return
        self._run_async(
            "正在從團隊共用資料夾拉取最新進度 (Pull)",
            lambda: self.git.pull(self.current_repo, remote="origin"),
            success_popup="已成功拉取最新進度 (Pull)！",
        )

    def _do_push(self) -> None:
        if not self.current_repo:
            return
        self._run_async(
            "正在推送進度到團隊共用資料夾 (Push)",
            lambda: self.git.push(self.current_repo, remote="origin"),
            success_popup="已成功推送到團隊共用資料夾 (Push)！",
        )

    def _do_fetch(self) -> None:
        if not self.current_repo:
            return
        self._run_async(
            "正在抓取遠端分支清單 (Fetch)",
            lambda: self.git.fetch(self.current_repo, remote="origin"),
        )

    def _do_commit(self, push_after: bool) -> None:
        if not self.current_repo:
            return
        if not self._ensure_identity_before_commit():
            return

        is_merging = bool(self.current_status and self.current_status.is_merging)
        files = self._get_checked_files()
        msg = self.commit_msg_edit.toPlainText().strip()

        if not files and not is_merging:
            QMessageBox.warning(self, "未勾選檔案", "請至少勾選一個要提交的檔案。")
            return
        if not msg:
            QMessageBox.warning(self, "未輸入提交訊息", "請在提交說明欄位輸入這次的修改內容。")
            self.commit_msg_edit.setFocus()
            return

        label = "提交並推送 (Commit & Push)" if push_after else "提交 (Commit)"

        def _after(res: GitResult) -> None:
            if res.ok:
                self.commit_msg_edit.clear()
                self.status_msg.setText(f"✅ {label} 完成")
                if push_after:
                    QMessageBox.information(self, "提交並推送成功", "✅ 變更已提交並推送到團隊共用資料夾！")
            else:
                self.status_msg.setText(f"❌ {label} 失敗")
                self._handle_git_failure(label, res)

        self._run_async(
            label,
            lambda: self.git.commit_files(
                self.current_repo,
                files=files,
                message=msg,
                push_after=push_after,
                remote="origin",
                is_merging=is_merging,
            ),
            on_done=_after,
        )

    def _discard_selected_file(self) -> None:
        ch = self._get_selected_change()
        if not ch or not self.current_repo:
            return
        warn_action = "永久刪除此未追蹤的新檔案" if ch.is_untracked else "還原此檔案的所有未提交修改"
        ans = QMessageBox.warning(
            self,
            "確認還原變更",
            f"確定要{warn_action}嗎？此操作無法復原！\n\n檔案：{ch.path}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._run_async(
            f"還原檔案 {ch.path}",
            lambda: self.git.discard_file(self.current_repo, ch),
        )

    def _do_abort_merge(self) -> None:
        if not self.current_repo:
            return
        ans = QMessageBox.question(
            self,
            "確認取消合併",
            "確定要放棄目前的合併並回到合併前的狀態嗎？",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._run_async(
            "取消合併 (Merge Abort)",
            lambda: self.git.abort_merge(self.current_repo),
            success_popup="已取消合併並還原至合併前狀態。",
        )

    # --- Branch Operations ---
    def _do_create_branch(self) -> None:
        if not self.current_repo:
            return
        name, ok = QInputDialog.getText(
            self,
            "建立新分支",
            "請輸入新分支名稱（例如 feat/login 或 fix/report-bug）：",
        )
        if not ok or not name.strip():
            return
        clean_name = name.strip().replace(" ", "-")
        self._run_async(
            f"建立並切換至新分支 {clean_name}",
            lambda: self.git.create_branch(self.current_repo, clean_name, checkout=True),
            success_popup=f"已建立並切換到新分支：{clean_name}",
        )

    def _selected_local_branch(self) -> BranchInfo | None:
        row = self.local_branch_table.currentRow()
        if row < 0 or row >= len(self.local_branches):
            return None
        return self.local_branches[row]

    def _selected_remote_branch(self) -> BranchInfo | None:
        row = self.remote_branch_table.currentRow()
        if row < 0 or row >= len(self.remote_branches):
            return None
        return self.remote_branches[row]

    def _checkout_selected_local(self) -> None:
        b = self._selected_local_branch()
        if not b:
            QMessageBox.information(self, "未選擇分支", "請先在表格中點選一個本機分支。")
            return
        if b.is_current:
            return
        self._run_async(
            f"切換分支至 {b.name}",
            lambda: self.git.checkout_branch(self.current_repo, b.name, is_remote=False),
        )

    def _checkout_selected_remote(self) -> None:
        b = self._selected_remote_branch()
        if not b:
            QMessageBox.information(self, "未選擇分支", "請先在下方表格點選一個遠端分支。")
            return
        self._run_async(
            f"拉取並切換至遠端分支 {b.name}",
            lambda: self.git.checkout_branch(self.current_repo, b.name, is_remote=True),
        )

    def _merge_selected_local(self) -> None:
        b = self._selected_local_branch()
        if not b or not self.current_status:
            QMessageBox.information(self, "未選擇分支", "請先選擇要合併進來的本機分支。")
            return
        if b.is_current:
            QMessageBox.warning(self, "無法合併", "不能將目前所在的分支合併到自己。")
            return
        ans = QMessageBox.question(
            self,
            "確認合併分支",
            f"確定要將分支「{b.name}」合併到目前分支「{self.current_status.branch}」嗎？",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._run_async(
            f"合併 {b.name} 到 {self.current_status.branch}",
            lambda: self.git.merge_branch(self.current_repo, b.name),
            success_popup=f"已成功將 {b.name} 合併到 {self.current_status.branch}！",
        )

    def _delete_selected_local(self) -> None:
        b = self._selected_local_branch()
        if not b:
            QMessageBox.information(self, "未選擇分支", "請先選擇要刪除的本機分支。")
            return
        if b.is_current:
            QMessageBox.warning(self, "無法刪除", "不能刪除目前正在使用的分支，請先切換到其他分支（如 main）。")
            return
        ans = QMessageBox.question(
            self,
            "確認刪除分支",
            f"確定要刪除本機分支「{b.name}」嗎？",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        def _after(res: GitResult) -> None:
            if res.ok:
                self.status_msg.setText(f"✅ 已刪除分支 {b.name}")
                return
            if "not fully merged" in res.stderr.lower():
                ans2 = QMessageBox.warning(
                    self,
                    "分支尚未完全合併",
                    f"分支「{b.name}」還有未合併的提交，確定要強制刪除 (-D) 嗎？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if ans2 == QMessageBox.StandardButton.Yes:
                    self._run_async(
                        f"強制刪除分支 {b.name}",
                        lambda: self.git.delete_branch(self.current_repo, b.name, force=True),
                    )
                    return
            self._handle_git_failure("刪除分支", res)

        self._run_async(
            f"刪除分支 {b.name}",
            lambda: self.git.delete_branch(self.current_repo, b.name, force=False),
            on_done=_after,
        )

    def _open_merge_wizard(self) -> None:
        if not self.current_repo or not self.current_status:
            return
        names = [b.name for b in self.local_branches]
        if len(names) < 2:
            QMessageBox.information(self, "分支數量不足", "目前只有一個本機分支，請先建立或拉取其他開發分支再進行合併。")
            return
        dlg = MergeWizardDialog(
            local_branches=names,
            current_branch=self.current_status.branch,
            parent=self,
        )
        if dlg.exec() != MergeWizardDialog.DialogCode.Accepted:
            return
        src, dst, pull_first, push_after = dlg.get_options()

        def _after(res: GitResult) -> None:
            if res.ok:
                self.status_msg.setText(f"✅ 已合併 {src} → {dst}")
                QMessageBox.information(self, "合併成功", res.stdout.strip() or f"已成功將 {src} 合併到 {dst}！")
            else:
                self.status_msg.setText("❌ 合併過程發生衝突或錯誤")
                if self.current_status and self.current_status.is_merging:
                    self.tabs.setCurrentIndex(0)
                self._handle_git_failure("合併分支", res)

        self._run_async(
            f"合併 {src} → {dst}",
            lambda: self.git.merge_into_target(
                self.current_repo,
                source_branch=src,
                target_branch=dst,
                pull_first=pull_first,
                push_after=push_after,
            ),
            on_done=_after,
        )

    def _do_stash_push(self) -> None:
        if not self.current_repo:
            return
        self._run_async(
            "暫存目前修改 (Stash)",
            lambda: self.git.stash_push(self.current_repo, "TeamGit 自動暫存"),
            success_popup="已將目前未提交的修改暫存起來！",
        )

    def _do_stash_pop(self) -> None:
        if not self.current_repo:
            return
        self._run_async(
            "取回暫存修改 (Stash Pop)",
            lambda: self.git.stash_pop(self.current_repo),
            success_popup="已取回最近一次暫存的修改！",
        )

    # --- Wizards ---
    def _open_setup_wizard(self) -> None:
        dlg = SetupWizardDialog(
            git_service=self.git,
            current_repo=self.current_repo,
            last_shared_dir=self.config.get_last_shared_dir(),
            on_repo_ready=self.load_repo,
            on_shared_used=self.config.set_last_shared_dir,
            parent=self,
        )
        dlg.exec()
        if self.current_repo:
            self.refresh_all()

    def _open_azure_sync(self) -> None:
        if not self.current_repo or not self.current_status:
            return
        dlg = AzureSyncDialog(
            git_service=self.git,
            repo_path=self.current_repo,
            current_branch=self.current_status.branch,
            local_branches=[b.name for b in self.local_branches],
            parent=self,
        )
        dlg.exec()
        if dlg.did_sync:
            self.refresh_all()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("TeamGit")
    app.setStyleSheet(APP_STYLESHEET)

    win = TeamGitWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
