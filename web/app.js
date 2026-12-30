/* ==========================================================================
   TeamGit Modern Web UI Controller
   ========================================================================== */

(() => {
  "use strict";

  const state = {
    currentRepo: "",
    recentRepos: [],
    lastSharedDir: "",
    activeView: "changes",
    snapshot: null,
    selectedFile: null,
    checkedFiles: new Set(),
    selectedCommitHash: null,
    busy: false,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const api = () => window.pywebview?.api;

  // ------------------------------------------------------------------------
  // Toast & Busy Helpers
  // ------------------------------------------------------------------------
  function showToast(message, type = "info", duration = 3400) {
    const container = $("#toast-container");
    const el = document.createElement("div");
    el.className = "toast";
    el.dataset.type = type;
    el.textContent = message;
    container.appendChild(el);
    window.setTimeout(() => {
      el.remove();
    }, duration);
  }

  function setBusy(isBusy, label = "正在執行 Git 指令...") {
    state.busy = isBusy;
    const pill = $("#busy-pill");
    $("#busy-text").textContent = label;
    pill.hidden = !isBusy;
  }

  function setStatus(text) {
    $("#status-message").textContent = text;
  }

  async function runAction(label, fn, { successMsg = "", refresh = true } = {}) {
    if (state.busy) {
      showToast("目前已有 Git 指令正在執行，請稍候完成。", "info");
      return null;
    }
    setBusy(true, label);
    setStatus(`執行中：${label}...`);
    try {
      const res = await fn();
      if (res?.logs) renderConsoleLogs(res.logs);
      if (res && res.ok === false) {
        setStatus(`失敗：${label}`);
        await handleGitError(label, res);
      } else {
        setStatus(`完成：${label}`);
        if (successMsg) showToast(successMsg, "success");
      }
      if (refresh && state.currentRepo) {
        await refreshRepo();
      }
      return res;
    } catch (err) {
      setStatus(`失敗：${label}`);
      showToast(`${label} 發生錯誤：${err}`, "error", 5000);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function handleGitError(title, res) {
    if (res.is_dubious_ownership) {
      const fixNow = await askConfirm(
        "偵測到 Windows 權限阻擋",
        `${res.combined_output || res.error}\n\n是否要立即自動執行 safe.directory 權限修復？`,
        "立即修復",
        false
      );
      if (fixNow) {
        const fix = await api().auto_fix_dubious_ownership(res.stderr || "", state.currentRepo);
        if (fix.ok) {
          showToast("已加入安全路徑，請再試一次剛剛的操作！", "success");
          return;
        }
      }
    }
    showToast(`${title}失敗：${res.hint || res.stderr || res.error || "請查看指令紀錄"}`, "error", 5500);
  }

  // ------------------------------------------------------------------------
  // Native <dialog> Helpers (with closedby fallback per modern-web-guidance)
  // ------------------------------------------------------------------------
  function setupDialogFallbacks() {
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      const outside = (e, dialog) => {
        const r = dialog.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      for (const dialog of $$('dialog[closedby="any"]')) {
        let pressedOutside = false;
        dialog.addEventListener("pointerdown", (e) => {
          pressedOutside = outside(e, dialog);
        });
        dialog.addEventListener("pointerup", (e) => {
          if (pressedOutside && outside(e, dialog)) dialog.close();
        });
      }
    }
  }

  function askConfirm(title, message, okText = "確定執行", isDanger = true) {
    return new Promise((resolve) => {
      const dlg = $("#confirm-dialog");
      $("#confirm-title").textContent = title;
      $("#confirm-message").textContent = message;
      const okBtn = $("#confirm-ok-btn");
      okBtn.textContent = okText;
      okBtn.className = isDanger ? "btn btn-danger" : "btn btn-primary";

      const onClose = () => {
        const val = dlg.returnValue;
        dlg.returnValue = "";
        dlg.removeEventListener("close", onClose);
        resolve(val === "ok");
      };
      dlg.addEventListener("close", onClose);
      dlg.showModal();
    });
  }

  // ------------------------------------------------------------------------
  // Dark / Light Theme Toggle (per modern-web-guidance dark-mode-toggle)
  // ------------------------------------------------------------------------
  function getEffectiveScheme() {
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta.content === "dark" || meta.content === "light") return meta.content;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyColorScheme(scheme, syncBackend = true) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    meta.content = scheme;
    try {
      if (scheme === "light dark") localStorage.removeItem("color-scheme");
      else localStorage.setItem("color-scheme", scheme);
    } catch {}
    if (syncBackend && api()) {
      const resolved = scheme === "light dark" ? getEffectiveScheme() : scheme;
      api().set_theme(resolved);
    }
  }

  function toggleTheme() {
    const current = getEffectiveScheme();
    const target = current === "dark" ? "light" : "dark";
    applyColorScheme(target, true);
  }

  // ------------------------------------------------------------------------
  // Navigation & View Switching
  // ------------------------------------------------------------------------
  const VIEW_TITLES = {
    changes: "變更與提交",
    branches: "分支與合併",
    history: "提交歷史",
  };

  function switchView(viewName) {
    state.activeView = viewName;
    $("#page-title").textContent = VIEW_TITLES[viewName] || "變更與提交";
    for (const btn of $$(".nav-item[data-view]")) {
      if (btn.dataset.view === viewName) {
        btn.setAttribute("aria-current", "page");
      } else {
        btn.removeAttribute("aria-current");
      }
    }
    const hasRepo = Boolean(state.currentRepo);
    $("#view-welcome").hidden = hasRepo;
    $("#view-changes").hidden = !hasRepo || viewName !== "changes";
    $("#view-branches").hidden = !hasRepo || viewName !== "branches";
    $("#view-history").hidden = !hasRepo || viewName !== "history";
  }

  function setRepoControlsEnabled(enabled) {
    for (const id of [
      "#branch-switcher-btn",
      "#btn-topbar-checkout",
      "#btn-pull",
      "#btn-push",
      "#btn-refresh",
      "#btn-azure-nav",
      "#btn-commit-only",
      "#btn-commit-push",
    ]) {
      const el = $(id);
      if (el) el.disabled = !enabled;
    }
  }

  // ------------------------------------------------------------------------
  // Repo Loading & Rendering
  // ------------------------------------------------------------------------
  function renderRepoSelect() {
    const sel = $("#repo-select");
    sel.innerHTML = "";
    if (!state.recentRepos.length) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "（尚未開啟專案）";
      sel.appendChild(opt);
      return;
    }
    for (const repo of state.recentRepos) {
      const opt = document.createElement("option");
      opt.value = repo.path;
      opt.textContent = repo.name;
      opt.title = repo.path;
      if (repo.path.toLowerCase() === state.currentRepo.toLowerCase()) {
        opt.selected = true;
      }
      sel.appendChild(opt);
    }
  }

  async function openRepoPath(path) {
    const res = await api().open_repo(path);
    if (!res.ok) {
      if (res.is_dubious_ownership) {
        const ok = await askConfirm("需要加入信任資料夾", res.error, "加入信任並開啟", false);
        if (ok) {
          await api().auto_fix_dubious_ownership(res.stderr || "", path);
          return openRepoPath(path);
        }
        return;
      }
      showToast(res.error || "無法開啟專案", "error", 5000);
      return;
    }
    state.currentRepo = res.repo_path;
    state.recentRepos = res.recent_repos || state.recentRepos;
    state.selectedFile = null;
    state.checkedFiles.clear();
    renderRepoSelect();
    setRepoControlsEnabled(true);
    switchView(state.activeView);
    await refreshRepo();
  }

  async function refreshRepo() {
    if (!state.currentRepo) return;
    const limit = Number($("#history-limit").value || 60);
    const search = $("#history-search").value.trim();
    const snap = await api().get_repo_snapshot(state.currentRepo, limit, search);
    if (!snap.ok) {
      showToast(snap.error || "讀取專案狀態失敗", "error");
      return;
    }
    state.snapshot = snap;
    state.recentRepos = snap.recent_repos || state.recentRepos;
    renderRepoSelect();
    renderStatusAndChanges(snap.status);
    renderBranches(snap.local_branches, snap.remote_branches);
    renderHistory(snap.commits);
    renderBranchPopover(snap.local_branches, snap.remote_branches);
    if (snap.logs) renderConsoleLogs(snap.logs);
    setStatus(`已更新：${state.currentRepo}`);
  }

  function renderStatusAndChanges(st) {
    $("#current-branch-name").textContent = st.branch || "(無分支)";
    const syncPill = $("#sync-status-pill");
    syncPill.hidden = false;
    if (st.upstream) {
      const parts = [];
      if (st.ahead) parts.push(`↑ ${st.ahead} 待推`);
      if (st.behind) parts.push(`↓ ${st.behind} 待拉`);
      if (parts.length) {
        syncPill.textContent = parts.join("  ");
        syncPill.dataset.state = "pending";
      } else {
        syncPill.textContent = "已與團隊同步";
        syncPill.dataset.state = "synced";
      }
    } else {
      syncPill.textContent = "本機分支（未綁遠端）";
      syncPill.dataset.state = "local";
    }

    const origin = st.remotes?.origin || "尚未設定";
    const azure = st.remotes?.azure || "未設定";
    const summary = $("#remote-summary");
    summary.textContent = `團隊共用：${origin}   •   Azure：${azure}`;
    summary.title = `origin: ${origin}\nazure: ${azure}`;

    // Conflict banner
    const banner = $("#conflict-banner");
    if (st.is_merging) {
      banner.hidden = false;
      if (st.conflicted_count > 0) {
        $("#conflict-message").textContent =
          `合併衝突中（剩餘 ${st.conflicted_count} 個衝突檔案）：請點選標記「衝突」的檔案開啟編輯解決，存檔後勾選並提交即可完成合併。`;
      } else {
        $("#conflict-message").textContent =
          "合併衝突已全部解決！請輸入提交說明並按「提交並推送」完成合併。";
      }
      if (!$("#commit-message").value.trim()) {
        $("#commit-message").value = `Merge conflicts resolved on ${st.branch}`;
      }
    } else {
      banner.hidden = true;
    }

    // Changes list
    const changes = st.changes || [];
    $("#changes-count-title").textContent = `變更檔案 (${changes.length})`;
    $("#nav-changes-badge").textContent = String(changes.length);

    // Default-check any newly discovered files
    const currentPaths = new Set(changes.map((c) => c.path));
    for (const p of Array.from(state.checkedFiles)) {
      if (!currentPaths.has(p)) state.checkedFiles.delete(p);
    }
    if (state.checkedFiles.size === 0 && changes.length > 0) {
      for (const c of changes) state.checkedFiles.add(c.path);
    }

    const listEl = $("#changes-list");
    listEl.innerHTML = "";

    if (!changes.length) {
      state.selectedFile = null;
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "目前工作區很乾淨，沒有未提交的變更。";
      listEl.appendChild(empty);
      renderDiffEmpty("目前工作區很乾淨，沒有未提交的變更");
      syncSelectAllCheckbox(0, 0);
      return;
    }

    // Keep previous selection if still present, else select first item
    if (!state.selectedFile || !currentPaths.has(state.selectedFile.path)) {
      state.selectedFile = changes[0];
    } else {
      state.selectedFile = changes.find((c) => c.path === state.selectedFile.path) || changes[0];
    }

    for (const ch of changes) {
      const row = document.createElement("div");
      row.className = "file-row";
      row.setAttribute("role", "option");
      const isSelected = state.selectedFile && state.selectedFile.path === ch.path;
      row.setAttribute("aria-selected", String(isSelected));

      const checkWrap = document.createElement("div");
      checkWrap.className = "file-check-wrap";
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.className = "checkbox-custom";
      chk.checked = state.checkedFiles.has(ch.path);
      chk.setAttribute("aria-label", `勾選 ${ch.path}`);
      chk.addEventListener("click", (e) => e.stopPropagation());
      chk.addEventListener("change", () => {
        if (chk.checked) state.checkedFiles.add(ch.path);
        else state.checkedFiles.delete(ch.path);
        syncSelectAllCheckbox(changes.length, state.checkedFiles.size);
      });
      checkWrap.appendChild(chk);

      const badge = document.createElement("span");
      badge.className = "status-badge";
      badge.dataset.kind = ch.status_label;
      badge.textContent = ch.status_label;

      const meta = document.createElement("div");
      meta.className = "file-meta";
      const nameSpan = document.createElement("span");
      nameSpan.className = "file-name truncate";
      nameSpan.textContent = ch.name;
      nameSpan.title = ch.path;
      meta.appendChild(nameSpan);

      const subParts = [];
      if (ch.dir) subParts.push(ch.dir);
      if (ch.orig_path) subParts.push(`原：${ch.orig_path}`);
      if (subParts.length) {
        const dirSpan = document.createElement("span");
        dirSpan.className = "file-dir truncate";
        dirSpan.textContent = subParts.join("  •  ");
        meta.appendChild(dirSpan);
      }

      row.append(checkWrap, badge, meta);
      row.addEventListener("click", () => selectFileChange(ch, row));
      listEl.appendChild(row);
    }

    syncSelectAllCheckbox(changes.length, state.checkedFiles.size);
    loadSelectedFileDiff(state.selectedFile);
  }

  function syncSelectAllCheckbox(total, checked) {
    const master = $("#chk-select-all");
    if (total === 0) {
      master.checked = false;
      master.indeterminate = false;
      return;
    }
    master.checked = checked === total;
    master.indeterminate = checked > 0 && checked < total;
  }

  function selectFileChange(ch, clickedRow) {
    state.selectedFile = ch;
    for (const r of $$("#changes-list .file-row")) {
      r.setAttribute("aria-selected", String(r === clickedRow));
    }
    loadSelectedFileDiff(ch);
  }

  function renderDiffEmpty(msg) {
    $("#diff-filename").textContent = msg;
    $("#diff-delta").hidden = true;
    $("#btn-open-file").disabled = true;
    $("#btn-reveal-file").disabled = true;
    $("#btn-discard-file").disabled = true;
    const viewer = $("#diff-viewer");
    viewer.innerHTML = "";
  }

  async function loadSelectedFileDiff(ch) {
    if (!ch || !state.currentRepo) {
      renderDiffEmpty("請點選左側檔案查看程式碼差異 (Diff)");
      return;
    }
    $("#diff-filename").textContent = ch.path;
    $("#btn-open-file").disabled = false;
    $("#btn-reveal-file").disabled = false;
    $("#btn-discard-file").disabled = false;

    const res = await api().get_file_diff(state.currentRepo, ch.path, ch.is_untracked);
    const delta = $("#diff-delta");
    if (res.adds || res.dels) {
      delta.innerHTML = `<span class="delta-add">+${res.adds}</span><span class="delta-del">-${res.dels}</span>`;
      delta.hidden = false;
    } else {
      delta.hidden = true;
    }
    renderColoredDiff($("#diff-viewer"), res.diff || "");
  }

  function renderColoredDiff(container, text) {
    container.innerHTML = "";
    const frag = document.createDocumentFragment();
    for (const line of (text || "").split("\n")) {
      const div = document.createElement("div");
      div.className = "diff-line";
      if (line.startsWith("<<<<<<<") || line.startsWith("=======") || line.startsWith(">>>>>>>")) {
        div.classList.add("diff-line-conflict");
      } else if (line.startsWith("@@")) {
        div.classList.add("diff-line-hunk");
      } else if (line.startsWith("diff --git") || line.startsWith("commit ")) {
        div.classList.add("diff-line-meta");
      } else if (
        line.trim() === "---" ||
        line.startsWith("--- ") ||
        line.startsWith("+++ ") ||
        line.startsWith("index ") ||
        line.startsWith("Author:") ||
        line.startsWith("Commit:") ||
        line.startsWith("AuthorDate:") ||
        line.startsWith("CommitDate:") ||
        line.startsWith("new file") ||
        line.startsWith("deleted file")
      ) {
        div.classList.add("diff-line-header");
      } else if (line.startsWith("+")) {
        div.classList.add("diff-line-add");
      } else if (line.startsWith("-")) {
        div.classList.add("diff-line-del");
      }
      div.textContent = line || " ";
      frag.appendChild(div);
    }
    container.appendChild(frag);
  }

  // ------------------------------------------------------------------------
  // Quick Checkout Popover & Branches Table
  // ------------------------------------------------------------------------
  function renderBranchPopover(localBranches, remoteBranches) {
    const query = ($("#branch-filter-input").value || "").trim().toLowerCase();
    const list = $("#branch-popover-list");
    list.innerHTML = "";

    const locals = localBranches.filter((b) => !query || b.name.toLowerCase().includes(query));
    const remotes = remoteBranches.filter((b) => !query || b.name.toLowerCase().includes(query));

    if (locals.length) {
      const title = document.createElement("div");
      title.className = "popover-group-title";
      title.textContent = `本機分支 (${locals.length})`;
      list.appendChild(title);

      for (const b of locals) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "popover-branch-item";
        btn.dataset.current = String(b.is_current);
        const left = document.createElement("span");
        left.className = "truncate";
        left.textContent = b.name;
        const right = document.createElement("span");
        right.className = "muted-hint";
        right.textContent = b.is_current ? "● 目前使用" : "Checkout";
        btn.append(left, right);
        btn.addEventListener("click", async () => {
          $("#branch-switcher-popover").hidePopover?.();
          if (b.is_current) return;
          await runAction(
            `Checkout 切換分支至 ${b.name}`,
            () => api().checkout_branch(state.currentRepo, b.name, false),
            { successMsg: `已切換至分支：${b.name}` }
          );
        });
        list.appendChild(btn);
      }
    }

    if (remotes.length) {
      const title = document.createElement("div");
      title.className = "popover-group-title";
      title.textContent = `遠端分支 (${remotes.length})`;
      list.appendChild(title);

      for (const b of remotes) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "popover-branch-item";
        const left = document.createElement("span");
        left.className = "truncate";
        left.textContent = b.name;
        const right = document.createElement("span");
        right.className = "muted-hint";
        right.textContent = "拉取並 Checkout";
        btn.append(left, right);
        btn.addEventListener("click", async () => {
          $("#branch-switcher-popover").hidePopover?.();
          await runAction(
            `拉取並 Checkout 遠端分支 ${b.name}`,
            () => api().checkout_branch(state.currentRepo, b.name, true),
            { successMsg: `已拉取並切換至分支：${b.name}` }
          );
        });
        list.appendChild(btn);
      }
    }

    if (!locals.length && !remotes.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "找不到符合的分支名稱";
      list.appendChild(empty);
    }
  }

  function renderBranches(localBranches, remoteBranches) {
    $("#nav-branches-badge").textContent = String(localBranches.length);
    const localBody = $("#local-branches-body");
    localBody.innerHTML = "";

    for (const b of localBranches) {
      const tr = document.createElement("tr");

      const tdName = document.createElement("td");
      tdName.style.fontWeight = b.is_current ? "700" : "500";
      if (b.is_current) tdName.style.color = "var(--primary)";
      tdName.textContent = b.name;

      const tdStatus = document.createElement("td");
      if (b.is_current) {
        const pill = document.createElement("span");
        pill.className = "branch-current-pill";
        pill.textContent = "● 目前使用";
        tdStatus.appendChild(pill);
      }

      const tdUp = document.createElement("td");
      tdUp.className = "cell-muted";
      tdUp.textContent = b.upstream || "—";

      const tdHash = document.createElement("td");
      tdHash.className = "cell-hash";
      tdHash.textContent = b.commit_hash;

      const tdSubj = document.createElement("td");
      tdSubj.textContent = b.subject;

      const tdAct = document.createElement("td");
      tdAct.className = "col-actions";
      const wrap = document.createElement("div");
      wrap.className = "row-actions";

      const btnCo = document.createElement("button");
      btnCo.type = "button";
      btnCo.className = b.is_current ? "btn btn-ghost btn-xs" : "btn btn-primary btn-xs";
      btnCo.textContent = b.is_current ? "使用中" : "Checkout";
      btnCo.disabled = b.is_current;
      btnCo.addEventListener("click", () =>
        runAction(
          `Checkout 切換分支至 ${b.name}`,
          () => api().checkout_branch(state.currentRepo, b.name, false),
          { successMsg: `已切換至分支：${b.name}` }
        )
      );
      wrap.appendChild(btnCo);

      if (!b.is_current) {
        const btnMerge = document.createElement("button");
        btnMerge.type = "button";
        btnMerge.className = "btn btn-outline btn-xs";
        btnMerge.textContent = "合併";
        btnMerge.addEventListener("click", async () => {
          const cur = state.snapshot?.status?.branch || "";
          const ok = await askConfirm(
            "確認合併分支",
            `確定要將分支「${b.name}」合併到目前分支「${cur}」嗎？`,
            "確定合併",
            false
          );
          if (!ok) return;
          await runAction(
            `合併 ${b.name} 到 ${cur}`,
            () => api().merge_branch(state.currentRepo, b.name),
            { successMsg: `已將 ${b.name} 合併進 ${cur}` }
          );
        });
        wrap.appendChild(btnMerge);

        const btnDel = document.createElement("button");
        btnDel.type = "button";
        btnDel.className = "btn btn-danger btn-xs";
        btnDel.textContent = "刪除";
        btnDel.addEventListener("click", async () => {
          const ok = await askConfirm("確認刪除分支", `確定要刪除本機分支「${b.name}」嗎？`, "刪除分支", true);
          if (!ok) return;
          const res = await runAction(`刪除分支 ${b.name}`, () =>
            api().delete_branch(state.currentRepo, b.name, false)
          );
          if (res && !res.ok && res.not_fully_merged) {
            const force = await askConfirm(
              "分支尚未完全合併",
              `分支「${b.name}」仍有尚未合併的提交，確定要強制刪除 (-D) 嗎？`,
              "強制刪除",
              true
            );
            if (force) {
              await runAction(
                `強制刪除分支 ${b.name}`,
                () => api().delete_branch(state.currentRepo, b.name, true),
                { successMsg: `已強制刪除分支 ${b.name}` }
              );
            }
          }
        });
        wrap.appendChild(btnDel);
      }

      tdAct.appendChild(wrap);
      tr.append(tdName, tdStatus, tdUp, tdHash, tdSubj, tdAct);
      localBody.appendChild(tr);
    }

    const remoteBody = $("#remote-branches-body");
    remoteBody.innerHTML = "";
    if (!remoteBranches.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 4;
      td.className = "empty-state";
      td.textContent = "尚無遠端分支（可按右上角「抓取遠端分支 (Fetch)」更新）";
      tr.appendChild(td);
      remoteBody.appendChild(tr);
      return;
    }

    for (const b of remoteBranches) {
      const tr = document.createElement("tr");
      const tdName = document.createElement("td");
      tdName.style.color = "var(--azure-soft-fg)";
      tdName.style.fontWeight = "600";
      tdName.textContent = b.name;

      const tdHash = document.createElement("td");
      tdHash.className = "cell-hash";
      tdHash.textContent = b.commit_hash;

      const tdSubj = document.createElement("td");
      tdSubj.textContent = b.subject;

      const tdAct = document.createElement("td");
      tdAct.className = "col-actions";
      const btnCo = document.createElement("button");
      btnCo.type = "button";
      btnCo.className = "btn btn-primary btn-xs";
      btnCo.textContent = "拉取並 Checkout";
      btnCo.addEventListener("click", () =>
        runAction(
          `拉取並 Checkout ${b.name}`,
          () => api().checkout_branch(state.currentRepo, b.name, true),
          { successMsg: `已拉取並切換至 ${b.name}` }
        )
      );
      tdAct.appendChild(btnCo);

      tr.append(tdName, tdHash, tdSubj, tdAct);
      remoteBody.appendChild(tr);
    }
  }

  // ------------------------------------------------------------------------
  // Commit History
  // ------------------------------------------------------------------------
  function renderHistory(commits) {
    const tbody = $("#history-body");
    tbody.innerHTML = "";
    if (!commits.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 6;
      td.className = "empty-state";
      td.textContent = "查無提交紀錄";
      tr.appendChild(td);
      tbody.appendChild(tr);
      $("#commit-detail-viewer").innerHTML = "";
      return;
    }

    commits.forEach((c, idx) => {
      const tr = document.createElement("tr");
      const isSelected = state.selectedCommitHash ? state.selectedCommitHash === c.full_hash : idx === 0;
      tr.setAttribute("aria-selected", String(isSelected));
      tr.style.cursor = "pointer";

      const tdGraph = document.createElement("td");
      tdGraph.className = "cell-graph";
      tdGraph.textContent = c.graph;

      const tdHash = document.createElement("td");
      tdHash.className = "cell-hash";
      tdHash.textContent = c.short_hash;

      const tdRef = document.createElement("td");
      if (c.refs) {
        const pill = document.createElement("span");
        pill.className = "ref-pill";
        pill.textContent = c.refs;
        tdRef.appendChild(pill);
      }

      const tdSubj = document.createElement("td");
      tdSubj.textContent = c.subject;

      const tdAuthor = document.createElement("td");
      tdAuthor.className = "cell-muted";
      tdAuthor.textContent = c.author;

      const tdDate = document.createElement("td");
      tdDate.className = "cell-muted";
      tdDate.textContent = c.rel_date;

      tr.append(tdGraph, tdHash, tdRef, tdSubj, tdAuthor, tdDate);
      tr.addEventListener("click", () => selectCommit(c.full_hash, tr));
      tbody.appendChild(tr);

      if (isSelected) {
        state.selectedCommitHash = c.full_hash;
        loadCommitDetails(c.full_hash);
      }
    });
  }

  function selectCommit(fullHash, clickedRow) {
    state.selectedCommitHash = fullHash;
    for (const r of $$("#history-body tr")) {
      r.setAttribute("aria-selected", String(r === clickedRow));
    }
    loadCommitDetails(fullHash);
  }

  async function loadCommitDetails(commitHash) {
    if (!state.currentRepo || !commitHash) return;
    const res = await api().get_commit_details(state.currentRepo, commitHash);
    renderColoredDiff($("#commit-detail-viewer"), res.details || "");
  }

  function renderConsoleLogs(logs) {
    const out = $("#console-output");
    out.textContent = (logs || []).join("\n");
    out.scrollTop = out.scrollHeight;
  }

  // ------------------------------------------------------------------------
  // Commit & Discard Actions
  // ------------------------------------------------------------------------
  async function doCommit(pushAfter) {
    if (!state.currentRepo) return;

    const id = state.snapshot?.identity || (await api().get_user_identity(state.currentRepo));
    if (!id.name || !id.email) {
      const goFix = await askConfirm(
        "尚未設定 Git 使用者資料",
        "這台電腦還沒設定 Git 姓名與 Email，無法建立 Commit。\n是否現在開啟「修復權限與使用者」設定？",
        "前往設定",
        false
      );
      if (goFix) openSetupWizard(3);
      return;
    }

    const isMerging = Boolean(state.snapshot?.status?.is_merging);
    const files = Array.from(state.checkedFiles);
    const msg = $("#commit-message").value.trim();

    if (!files.length && !isMerging) {
      showToast("請至少勾選一個要提交的檔案。", "error");
      return;
    }
    if (!msg) {
      showToast("請輸入 Commit 提交說明。", "error");
      $("#commit-message").focus();
      return;
    }

    const label = pushAfter ? "提交並推送 (Commit & Push)" : "提交 (Commit)";
    const res = await runAction(
      label,
      () => api().commit_files(state.currentRepo, files, msg, pushAfter),
      { successMsg: pushAfter ? "已提交並推送到團隊共用資料夾！" : "本機 Commit 成功！" }
    );
    if (res?.ok) {
      $("#commit-message").value = "";
      state.checkedFiles.clear();
    }
  }

  // ------------------------------------------------------------------------
  // Wizards: Setup, Azure, Merge, New Branch
  // ------------------------------------------------------------------------
  async function openSetupWizard(tabIndex = 0) {
    $("#bare-src").value = state.currentRepo || "";
    $("#bare-dst").value = state.lastSharedDir || "";
    $("#clone-src").value = state.lastSharedDir || "";
    $("#recon-local").value = state.currentRepo || "";
    $("#recon-shared").value = state.lastSharedDir || "";
    $("#safe-path").value = state.lastSharedDir || "";

    const id = await api().get_user_identity(state.currentRepo || "");
    $("#git-user-name").value = id.name || "";
    $("#git-user-email").value = id.email || "";

    activateWizardTab(tabIndex);
    $("#wizard-dialog").showModal();
  }

  function activateWizardTab(index) {
    const tabs = $$("#wizard-dialog .tab-btn");
    tabs.forEach((tab, i) => {
      const active = i === index;
      tab.setAttribute("aria-selected", String(active));
      const panel = $(`#${tab.dataset.panel}`);
      if (panel) panel.hidden = !active;
    });
  }

  function appendWizardLog(res) {
    const box = $("#wizard-output");
    box.textContent += `$ ${res.command || ""}\n${res.combined_output || res.stdout || ""}\n${"-".repeat(48)}\n`;
    box.scrollTop = box.scrollHeight;
  }

  function openAzureDialog() {
    if (!state.snapshot) return;
    const remotes = state.snapshot.status.remotes || {};
    $("#azure-origin-display").textContent = remotes.origin || "(尚未設定)";
    $("#azure-url-input").value = remotes.azure || "";

    const sel = $("#azure-branch-select");
    sel.innerHTML = "";
    const cur = state.snapshot.status.branch || "main";
    const names = (state.snapshot.local_branches || []).map((b) => b.name);
    const ordered = [];
    for (const c of ["main", "master", cur, ...names]) {
      if (c && !ordered.includes(c)) ordered.push(c);
    }
    for (const b of ordered) {
      const opt = document.createElement("option");
      opt.value = b;
      opt.textContent = b;
      if (b === cur) opt.selected = true;
      sel.appendChild(opt);
    }
    $("#azure-dialog").showModal();
  }

  function openMergeDialog() {
    if (!state.snapshot) return;
    const names = (state.snapshot.local_branches || []).map((b) => b.name);
    if (names.length < 2) {
      showToast("目前只有一個本機分支，請先建立或拉取其他開發分支再進行合併。", "info");
      return;
    }
    const cur = state.snapshot.status.branch || "";
    const srcSel = $("#merge-source");
    const dstSel = $("#merge-target");
    srcSel.innerHTML = "";
    dstSel.innerHTML = "";
    for (const n of names) {
      srcSel.add(new Option(n, n));
      dstSel.add(new Option(n, n));
    }
    const defaultDst = names.includes("main") ? "main" : names.includes("master") ? "master" : cur;
    dstSel.value = defaultDst;
    srcSel.value = cur !== defaultDst ? cur : names.find((n) => n !== defaultDst) || names[0];
    updateMergePreview();
    $("#merge-dialog").showModal();
  }

  function updateMergePreview() {
    const src = $("#merge-source").value;
    const dst = $("#merge-target").value;
    const steps = [`1. 切換到 ${dst}`];
    if ($("#merge-pull-first").checked) steps.push(`2. Pull origin/${dst}`);
    steps.push(`${steps.length + 1}. 合併 ${src} 進 ${dst}`);
    if ($("#merge-push-after").checked) steps.push(`${steps.length + 1}. Push ${dst} 到團隊共用資料夾`);
    $("#merge-preview").textContent = `執行流程：${steps.join(" → ")}`;
  }

  function openNewBranchDialog() {
    if (!state.snapshot) return;
    const cur = state.snapshot.status.branch || "";
    const baseSel = $("#new-branch-base");
    baseSel.innerHTML = "";
    for (const b of state.snapshot.local_branches || []) {
      const opt = new Option(b.is_current ? `${b.name}（目前分支）` : b.name, b.name);
      if (b.is_current) opt.selected = true;
      baseSel.add(opt);
    }
    $("#new-branch-name").value = "";
    $("#new-branch-dialog").showModal();
    $("#new-branch-name").focus();
  }

  // ------------------------------------------------------------------------
  // Event Binding
  // ------------------------------------------------------------------------
  function bindEvents() {
    // Sidebar nav
    for (const btn of $$(".nav-item[data-view]")) {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    }

    // Repo select & open
    $("#repo-select").addEventListener("change", (e) => {
      if (e.target.value) openRepoPath(e.target.value);
    });

    const pickAndOpenRepo = async () => {
      const res = await api().pick_folder(state.currentRepo || "");
      if (res.ok && res.path) await openRepoPath(res.path);
    };
    $("#btn-open-repo").addEventListener("click", pickAndOpenRepo);
    $("#btn-welcome-open").addEventListener("click", pickAndOpenRepo);

    // Setup Wizard triggers
    $("#btn-open-wizard-sm").addEventListener("click", () => openSetupWizard(0));
    $("#btn-wizard-nav").addEventListener("click", () => openSetupWizard(0));
    $("#btn-welcome-wizard").addEventListener("click", () => openSetupWizard(0));
    $("#btn-azure-nav").addEventListener("click", openAzureDialog);

    // Theme & Console
    $("#btn-theme-toggle").addEventListener("click", toggleTheme);
    $("#btn-toggle-console").addEventListener("click", () => {
      const drawer = $("#console-drawer");
      drawer.hidden = !drawer.hidden;
      $("#console-toggle-label").textContent = drawer.hidden ? "顯示指令紀錄" : "隱藏指令紀錄";
    });
    $("#btn-clear-logs").addEventListener("click", async () => {
      await api().clear_logs();
      $("#console-output").textContent = "";
    });

    // Topbar actions
    $("#btn-pull").addEventListener("click", () =>
      runAction("從團隊共用資料夾拉取 (Pull)", () => api().pull(state.currentRepo), {
        successMsg: "已成功拉取最新進度 (Pull)！",
      })
    );
    $("#btn-push").addEventListener("click", () =>
      runAction("推送到團隊共用資料夾 (Push)", () => api().push(state.currentRepo), {
        successMsg: "已成功推送到團隊共用資料夾 (Push)！",
      })
    );
    $("#btn-refresh").addEventListener("click", () => refreshRepo());

    // Branch Popover filter & new branch
    $("#branch-filter-input").addEventListener("input", () => {
      if (state.snapshot) renderBranchPopover(state.snapshot.local_branches, state.snapshot.remote_branches);
    });
    $("#branch-switcher-popover").addEventListener("toggle", (e) => {
      if (e.newState === "open") {
        $("#branch-filter-input").value = "";
        if (state.snapshot) renderBranchPopover(state.snapshot.local_branches, state.snapshot.remote_branches);
        $("#branch-filter-input").focus();
      }
    });
    $("#btn-popover-new-branch").addEventListener("click", () => {
      $("#branch-switcher-popover").hidePopover?.();
      openNewBranchDialog();
    });

    // Changes selection & commit
    const setAllChecked = (checked) => {
      const changes = state.snapshot?.status?.changes || [];
      state.checkedFiles.clear();
      if (checked) changes.forEach((c) => state.checkedFiles.add(c.path));
      for (const chk of $$("#changes-list .checkbox-custom")) chk.checked = checked;
      syncSelectAllCheckbox(changes.length, state.checkedFiles.size);
    };
    $("#chk-select-all").addEventListener("change", (e) => setAllChecked(e.target.checked));
    $("#btn-select-all").addEventListener("click", () => setAllChecked(true));
    $("#btn-select-none").addEventListener("click", () => setAllChecked(false));

    $("#btn-commit-only").addEventListener("click", () => doCommit(false));
    $("#btn-commit-push").addEventListener("click", () => doCommit(true));
    $("#commit-message").addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        doCommit(false);
      }
    });

    // File actions
    $("#btn-open-file").addEventListener("click", async () => {
      if (!state.selectedFile) return;
      const res = await api().open_file_in_editor(state.currentRepo, state.selectedFile.path);
      if (!res.ok) showToast(res.error || "開啟檔案失敗", "error");
    });
    $("#btn-reveal-file").addEventListener("click", () => {
      if (!state.selectedFile) return;
      api().reveal_in_explorer(state.currentRepo, state.selectedFile.path);
    });
    $("#btn-discard-file").addEventListener("click", async () => {
      if (!state.selectedFile) return;
      const ch = state.selectedFile;
      const action = ch.is_untracked ? "永久刪除此未追蹤的新檔案" : "還原此檔案的所有未提交修改";
      const ok = await askConfirm("確認還原變更", `確定要${action}嗎？此操作無法復原！\n\n檔案：${ch.path}`, "確定還原", true);
      if (!ok) return;
      await runAction(
        `還原檔案 ${ch.path}`,
        () => api().discard_file(state.currentRepo, ch.path, ch.is_untracked),
        { successMsg: `已還原：${ch.path}` }
      );
    });
    $("#btn-abort-merge").addEventListener("click", async () => {
      const ok = await askConfirm("確認取消合併", "確定要放棄目前的合併並回到合併前的狀態嗎？", "取消合併", true);
      if (!ok) return;
      await runAction("取消合併 (Abort)", () => api().abort_merge(state.currentRepo), {
        successMsg: "已取消合併並還原至合併前狀態。",
      });
    });

    // Branches view actions
    $("#btn-merge-wizard").addEventListener("click", openMergeDialog);
    $("#btn-new-branch").addEventListener("click", openNewBranchDialog);
    $("#btn-stash-push").addEventListener("click", () =>
      runAction("暫存目前修改 (Stash)", () => api().stash_push(state.currentRepo), {
        successMsg: "已將未提交的修改暫存起來！",
      })
    );
    $("#btn-stash-pop").addEventListener("click", () =>
      runAction("取回暫存 (Stash Pop)", () => api().stash_pop(state.currentRepo), {
        successMsg: "已取回最近一次暫存的修改！",
      })
    );
    $("#btn-fetch").addEventListener("click", () =>
      runAction("抓取遠端分支 (Fetch)", () => api().fetch(state.currentRepo), {
        successMsg: "已更新遠端分支清單！",
      })
    );

    // History search
    $("#btn-history-search").addEventListener("click", () => refreshRepo());
    $("#history-limit").addEventListener("change", () => refreshRepo());
    $("#history-search").addEventListener("keydown", (e) => {
      if (e.key === "Enter") refreshRepo();
    });

    // Wizard tabs & browse buttons
    $$("#wizard-dialog .tab-btn").forEach((tab, idx) => {
      tab.addEventListener("click", () => activateWizardTab(idx));
    });
    for (const btn of $$("[data-pick-for]")) {
      btn.addEventListener("click", async () => {
        const input = $(`#${btn.dataset.pickFor}`);
        const appendFrom = btn.dataset.appendGitFrom ? $(`#${btn.dataset.appendGitFrom}`).value : "";
        const res = await api().pick_folder(input.value || state.currentRepo || "", appendFrom);
        if (res.ok && res.path) input.value = res.path;
      });
    }
    $("#btn-pick-clone-dst").addEventListener("click", async () => {
      const res = await api().pick_folder("");
      if (!res.ok || !res.path) return;
      const src = $("#clone-src").value.trim().replaceAll("\\", "/").replace(/\/+$/, "");
      let name = src.split("/").pop() || "project";
      if (name.endsWith(".git")) name = name.slice(0, -4);
      $("#clone-dst").value = `${res.path}\\${name || "project"}`;
    });

    $("#btn-run-bare").addEventListener("click", async () => {
      const src = $("#bare-src").value.trim();
      const dst = $("#bare-dst").value.trim();
      if (!src || !dst) return showToast("請填寫本機專案路徑與共用目標路徑。", "error");
      state.lastSharedDir = dst;
      const res = await runAction(
        "建立共用 Bare Repo",
        () => api().create_bare_shared_repo(src, dst, $("#bare-reconfig").checked),
        { refresh: false }
      );
      if (res) {
        appendWizardLog(res);
        if (res.ok) {
          showToast("共用 Bare Repo 建立成功！", "success");
          await openRepoPath(src);
        }
      }
    });

    $("#btn-run-clone").addEventListener("click", async () => {
      const src = $("#clone-src").value.trim();
      const dst = $("#clone-dst").value.trim();
      if (!src || !dst) return showToast("請填寫共用 .git 路徑與本機下載資料夾。", "error");
      state.lastSharedDir = src;
      const res = await runAction("下載共用專案 (Clone)", () => api().clone_shared_repo(src, dst), { refresh: false });
      if (res) {
        appendWizardLog(res);
        if (res.ok) {
          showToast("專案下載完成！", "success");
          $("#wizard-dialog").close();
          await openRepoPath(dst);
        }
      }
    });

    $("#btn-run-reconnect").addEventListener("click", async () => {
      const local = $("#recon-local").value.trim();
      const shared = $("#recon-shared").value.trim();
      if (!local || !shared) return showToast("請填寫本機專案路徑與共用資料夾路徑。", "error");
      state.lastSharedDir = shared;
      const res = await runAction(
        "改連共用資料夾",
        () => api().connect_existing_to_shared(local, shared),
        { refresh: false }
      );
      if (res) {
        appendWizardLog(res);
        if (res.ok) {
          showToast("已成功改連共用資料夾並保留 Azure！", "success");
          await openRepoPath(local);
        }
      }
    });

    $("#btn-add-safe").addEventListener("click", async () => {
      const p = $("#safe-path").value.trim();
      if (!p) return showToast("請先輸入共用資料夾路徑。", "error");
      const res = await api().add_safe_directory(p);
      appendWizardLog(res);
      showToast(res.ok ? "已加入 safe.directory 信任名單！" : res.combined_output, res.ok ? "success" : "error");
    });

    $("#btn-add-safe-all").addEventListener("click", async () => {
      const ok = await askConfirm(
        "確認設定 safe.directory = *",
        "這會讓這台電腦的 Git 信任所有資料夾（適合公司信任的內網環境）。確定要設定嗎？",
        "確認設定",
        false
      );
      if (!ok) return;
      const res = await api().add_safe_directory_wildcard();
      appendWizardLog(res);
      showToast(res.ok ? "已設定萬用信任路徑 (*)" : res.combined_output, res.ok ? "success" : "error");
    });

    $("#btn-save-identity").addEventListener("click", async () => {
      const name = $("#git-user-name").value.trim();
      const email = $("#git-user-email").value.trim();
      if (!name || !email) return showToast("請填寫姓名與 Email。", "error");
      const res = await api().set_user_identity(name, email);
      appendWizardLog(res);
      showToast(res.ok ? "已儲存全域 Git 使用者設定！" : res.combined_output, res.ok ? "success" : "error");
      if (res.ok && state.currentRepo) await refreshRepo();
    });

    // Azure dialog actions
    $("#btn-save-azure-url").addEventListener("click", async () => {
      const url = $("#azure-url-input").value.trim();
      if (!url) return showToast("請輸入 Azure DevOps 網址。", "error");
      const res = await api().set_remote_url(state.currentRepo, "azure", url);
      $("#azure-output").textContent += `$ ${res.command}\n${res.combined_output}\n`;
      if (res.ok) {
        showToast("已更新 azure 遠端網址！", "success");
        await refreshRepo();
      } else {
        showToast(res.combined_output, "error");
      }
    });

    $("#btn-sync-to-azure").addEventListener("click", async () => {
      const branch = $("#azure-branch-select").value;
      const url = $("#azure-url-input").value.trim();
      const res = await runAction(`將分支 ${branch} 推回 Azure`, () =>
        api().sync_to_azure(state.currentRepo, branch, url)
      );
      if (res) {
        $("#azure-output").textContent += `${res.combined_output}\n`;
        if (res.ok) showToast(`已將 ${branch} 同步推回 Azure DevOps！`, "success");
      }
    });

    $("#btn-sync-from-azure").addEventListener("click", async () => {
      const branch = $("#azure-branch-select").value;
      const url = $("#azure-url-input").value.trim();
      const res = await runAction(`從 Azure 拉取分支 ${branch} 並同步給團隊`, () =>
        api().sync_from_azure(state.currentRepo, branch, url)
      );
      if (res) {
        $("#azure-output").textContent += `${res.combined_output}\n`;
        if (res.ok) showToast(`已從 Azure 拉取 ${branch} 並同步給團隊！`, "success");
      }
    });

    // Merge dialog actions
    $("#merge-source").addEventListener("change", updateMergePreview);
    $("#merge-target").addEventListener("change", updateMergePreview);
    $("#merge-pull-first").addEventListener("change", updateMergePreview);
    $("#merge-push-after").addEventListener("change", updateMergePreview);
    $("#btn-run-merge").addEventListener("click", async () => {
      const src = $("#merge-source").value;
      const dst = $("#merge-target").value;
      if (src === dst) return showToast("來源分支與目標分支不能相同。", "error");
      $("#merge-dialog").close();
      const res = await runAction(
        `合併 ${src} → ${dst}`,
        () =>
          api().merge_into_target(
            state.currentRepo,
            src,
            dst,
            $("#merge-pull-first").checked,
            $("#merge-push-after").checked
          ),
        { successMsg: `已成功將 ${src} 合併至 ${dst}！` }
      );
      if (res && !res.ok && state.snapshot?.status?.is_merging) {
        switchView("changes");
      }
    });

    // New branch dialog action
    const submitNewBranch = async () => {
      const name = $("#new-branch-name").value.trim();
      const base = $("#new-branch-base").value;
      if (!name) return showToast("請輸入新分支名稱。", "error");
      $("#new-branch-dialog").close();
      await runAction(
        `建立並 Checkout 分支 ${name}`,
        () => api().create_branch(state.currentRepo, name, base, true),
        { successMsg: `已建立並 Checkout 至新分支：${name}` }
      );
    };
    $("#btn-confirm-new-branch").addEventListener("click", submitNewBranch);
    $("#new-branch-name").addEventListener("keydown", (e) => {
      if (e.key === "Enter") submitNewBranch();
    });

    // Global F5 refresh
    window.addEventListener("keydown", (e) => {
      if (e.key === "F5") {
        e.preventDefault();
        refreshRepo();
      }
    });
  }

  // ------------------------------------------------------------------------
  // Bootstrap
  // ------------------------------------------------------------------------
  async function init() {
    setupDialogFallbacks();
    bindEvents();

    if (!api()) {
      setStatus("預覽模式（尚未連接後端 API）");
      return;
    }

    const initState = await api().get_initial_state();
    if (!initState.git_installed) {
      showToast(`找不到 Git：${initState.git_version}，請先安裝 Git for Windows`, "error", 8000);
      setStatus("找不到 Git");
      return;
    }

    $("#git-version-label").textContent = initState.git_version;
    state.recentRepos = initState.recent_repos || [];
    state.lastSharedDir = initState.last_shared_dir || "";
    renderRepoSelect();
    if (initState.theme === "light" || initState.theme === "dark") {
      applyColorScheme(initState.theme, false);
    }

    if (initState.current_repo) {
      state.currentRepo = initState.current_repo;
      setRepoControlsEnabled(true);
      switchView("changes");
      await refreshRepo();
    } else {
      setRepoControlsEnabled(false);
      switchView("changes");
    }
  }

  if (window.pywebview?.api) {
    init();
  } else {
    window.addEventListener("pywebviewready", init, { once: true });
    // Fallback if opened directly in browser for visual testing
    window.addEventListener("DOMContentLoaded", () => {
      window.setTimeout(() => {
        if (!window.pywebview?.api && !state.snapshot) init();
      }, 300);
    });
  }
})();
