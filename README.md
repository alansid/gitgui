# TeamGit — 三人團隊共用資料夾 Git 桌面工具

專為「內網共用資料夾 Bare Repo + 保留 Azure DevOps 同步能力」設計的輕量 Windows 桌面 Git GUI 工具。

## 主要功能

1. **🧭 連線精靈（零指令設定）**
   - **建立共用 Bare Repo（組長執行一次）**：直接從本機現有專案建立 `--bare` 共用資料庫，並自動把原本的 Azure `origin` 改名保留為 `azure`、新 `origin` 指向共用資料夾。
   - **下載共用專案（同事 Clone）**：輸入共用資料夾 `.git` 路徑一鍵下載，自動設定 `safe.directory` 排除 Windows `dubious ownership` 權限錯誤。
   - **現有專案改連共用資料夾**：不重抓，直接切換至共用資料夾並保留 `azure`。
   - **權限與 Git 使用者設定**：一鍵設定 `safe.directory` 與全域 `user.name` / `user.email`。
2. **📝 變更與提交**
   - 勾選要提交的檔案、即時語法上色 Diff 預覽（支援中文檔名與未追蹤新檔預覽）。
   - 支援「僅提交 (Commit)」與「🚀 一鍵提交並推送 (Commit & Push)」。
   - 發生合併衝突時自動顯示醒目橫幅，提供開啟衝突檔編輯或「取消合併 (Abort)」。
3. **🌿 分支與合併**
   - 建立分支、點兩下切換分支、拉取遠端分支、暫存變更 (Stash / Stash Pop)。
   - **🔀 一鍵合併回 `main` 精靈**：自動切換至 `main` → 拉取團隊最新進度 → 合併開發分支 → 自動推送。
4. **📜 提交歷史**
   - 檢視分支圖、Commit Hash、分支標籤、作者、時間與完整 Diff，並支援關鍵字搜尋。
5. **☁️ 同步 Azure DevOps**
   - 專屬按鈕一鍵「團隊最新進度 ➔ 推回 Azure」或「Azure 拉取 ➔ 同步給團隊」。

## 執行方式

- **免安裝直接執行（推薦發給同事）**：雙擊 `dist\TeamGitGUI.exe`（同事電腦只需已安裝 [Git for Windows](https://git-scm.com/download/win)，不需要安裝 Python）。
- **從原始碼執行**：
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```
- **重新打包 `.exe`**：執行 `build_exe.bat`。
