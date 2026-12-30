# TeamGit — 三人團隊共用資料夾 Git 桌面工具（Sourcetree 級 Modern Web 版）

專為「內網共用資料夾 Bare Repo ＋ 保留 Azure DevOps 同步」打造的輕量 Windows 桌面 Git 工具，單一執行檔僅約 **12.5 MB**（免裝 Python，同事雙擊即用）。

## 核心功能一覽

1. **Staged / Unstaged 雙區工作台＋並排 Diff 對比**
   - 清楚區分 **Staged（已暫存）**、**Unstaged（未暫存）** 與 **衝突檔案**，單鍵 `+` / `−`、全部暫存 / 取消暫存。
   - 支援 **單欄 (Unified) ⇄ 並排 (Split)** Diff 即時切換與左右行號顯示、`+N -M` 統計。
   - 支援 **Amend 修改上一次提交**、一鍵加入 `.gitignore`，衝突時提供 **採用我方 (Ours) / 採用對方 (Theirs)** 輔助解決。
2. **彩色 SVG 分支歷史圖＋進階 Commit 操作**
   - 仿 Sourcetree 彩色多車道 SVG 分支合併曲線圖、分支/遠端/標籤彩色膠囊，並支援分支範圍、作者與關鍵字篩選。
   - 支援單筆檔案差異檢視，以及 **從任意 Commit 建分支、建標籤、Cherry-pick 挑揀、Revert 還原、Reset (Soft/Mixed/Hard)、複製 Hash**。
3. **隨手可得的快速 Checkout 與分支管理**
   - 左上角與頂部工具列皆可一鍵開啟搜尋式 **Checkout 彈出選單**，快速切換本機／遠端分支或開新分支。
   - 分支管理支援 **一鍵合併回 `main` 精靈、Rebase（含衝突繼續/中止）、重新命名、刪除本機與遠端分支**。
4. **完整 Stash 暫存清單與版本標籤 (Tags) 管理**
   - 可命名儲存 Stash（含未追蹤新檔）、即時預覽每筆 Stash Diff、單筆 **套用 (Apply) / Pop / 刪除 (Drop)**。
   - 建立輕量／附註標籤、推送所有標籤到團隊共用資料夾、Checkout 或刪除標籤。
5. **連線精靈、Azure DevOps 雙向同步與開發快捷工具**
   - 內建一鍵建立 Bare Repo、同事 Clone（自動修復 Windows `dubious ownership`）、保留 `azure` 遠端雙向同步。
   - 頂部快捷開啟終端機（Windows Terminal / PowerShell）與專案資料夾，並支援 **深色 / 淺色雙主題一鍵切換**（同步 Windows 11 原生標題列）。

## 執行與打包
- **直接執行**：雙擊 `dist\TeamGitGUI.exe`（僅需已安裝 [Git for Windows](https://git-scm.com/download/win)）。
- **從原始碼啟動**：`.\.venv\Scripts\python.exe main.py`
- **重新打包 `.exe`**：執行 `build_exe.bat`
