/* ==========================================================================
   TeamGit v2.1 Modern Web UI Controller (Sourcetree-grade Features)
   ========================================================================== */

(() => {
  "use strict";

  const GRAPH_COLORS = [
    "#3b82f6",
    "#10b981",
    "#f59e0b",
    "#a855f7",
    "#ec4899",
    "#06b6d4",
    "#f97316",
    "#84cc16",
  ];

  const state = {
    currentRepo: "",
    recentRepos: [],
    lastSharedDir: "",
    activeView: "changes",
    snapshot: null,
    selectedFile: null, // { path, scope, is_untracked, ... }
    currentDiffText: "",
    diffMode: "unified", // "unified" | "split"
    selectedCommit: null,
    selectedCommitDiffText: "",
    selectedStashRef: null,
    renameTargetBranch: "",
    resetTargetCommit: null,
    busy: false,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));
  const api = () => window.pywebview?.api;

  // ------------------------------------------------------------------------
  // Toast, Busy & Status
  // ------------------------------------------------------------------------
  function showToast(message, type = "info", duration = 3400) {
    const container = $("#toast-container");
    const el = document.createElement("div");
    el.className = "toast";
    el.dataset.type = type;
    el.textContent = message;
    container.appendChild(el);
    window.setTimeout(() => el.remove(), duration);
  }

  function setBusy(isBusy, label = "正在執行 Git 指令...") {
    state.busy = isBusy;
    $("#busy-text").textContent = label;
    $("#busy-pill").hidden = !isBusy;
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
  // Native <dialog> Helpers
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
  // Theme Toggle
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
    const target = getEffectiveScheme() === "dark" ? "light" : "dark";
    applyColorScheme(target, true);
  }

  // ------------------------------------------------------------------------
  // Navigation
  // ------------------------------------------------------------------------
  const VIEW_TITLES = {
    changes: "變更與提交",
    history: "提交歷史圖",
    branches: "分支與合併",
    stashes: "暫存清單 (Stash)",
    tags: "標籤管理 (Tags)",
  };

  function switchView(viewName) {
    state.activeView = viewName;
    $("#page-title").textContent = VIEW_TITLES[viewName] || "變更與提交";
    for (const btn of $$(".nav-item[data-view]")) {
      if (btn.dataset.view === viewName) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    }
    const hasRepo = Boolean(state.currentRepo);
    $("#view-welcome").hidden = hasRepo;
    for (const v of ["changes", "history", "branches", "stashes", "tags"]) {
      $(`#view-${v}`).hidden = !hasRepo || viewName !== v;
    }
  }

  function setRepoControlsEnabled(enabled) {
    for (const id of [
      "#branch-switcher-btn",
      "#btn-topbar-checkout",
      "#btn-pull",
      "#btn-push",
      "#btn-open-terminal",
      "#btn-open-explorer",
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
  // Diff Engine: Unified & Side-by-Side Split with Line Numbers
  // ------------------------------------------------------------------------
  function parseUnifiedDiff(diffText) {
    const rawLines = (diffText || "").split("\n");
    const parsed = [];
    let oldLine = 0;
    let newLine = 0;
    let inHunk = false;

    for (const line of rawLines) {
      if (line.startsWith("@@")) {
        const m = line.match(/@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
        if (m) {
          oldLine = Number(m[1]);
          newLine = Number(m[2]);
          inHunk = true;
        }
        parsed.push({ type: "hunk", text: line });
      } else if (line.startsWith("<<<<<<<") || line.startsWith("=======") || line.startsWith(">>>>>>>")) {
        parsed.push({ type: "conflict", text: line });
      } else if (line.startsWith("diff --git") || line.startsWith("commit ")) {
        inHunk = false;
        parsed.push({ type: "meta", text: line });
      } else if (
        !inHunk &&
        (line.trim() === "---" ||
          line.startsWith("--- ") ||
          line.startsWith("+++ ") ||
          line.startsWith("index ") ||
          line.startsWith("Author:") ||
          line.startsWith("Commit:") ||
          line.startsWith("AuthorDate:") ||
          line.startsWith("CommitDate:") ||
          line.startsWith("new file") ||
          line.startsWith("deleted file"))
      ) {
        parsed.push({ type: "header", text: line });
      } else if (inHunk && line.startsWith("+")) {
        parsed.push({ type: "add", oldNo: "", newNo: newLine++, text: line });
      } else if (inHunk && line.startsWith("-")) {
        parsed.push({ type: "del", oldNo: oldLine++, newNo: "", text: line });
      } else if (inHunk && (line.startsWith(" ") || line === "")) {
        parsed.push({ type: "ctx", oldNo: oldLine++, newNo: newLine++, text: line });
      } else {
        parsed.push({ type: "plain", text: line });
      }
    }
    return parsed;
  }

  function renderDiff(container, diffText, mode = "unified") {
    container.innerHTML = "";
    if (!diffText) return;
    const rows = parseUnifiedDiff(diffText);
    const frag = document.createDocumentFragment();

    if (mode === "split") {
      const wrap = document.createElement("div");
      wrap.className = "diff-split-table";
      let i = 0;
      while (i < rows.length) {
        const r = rows[i];
        if (r.type === "del" || r.type === "add") {
          const dels = [];
          const adds = [];
          while (i < rows.length && rows[i].type === "del") dels.push(rows[i++]);
          while (i < rows.length && rows[i].type === "add") adds.push(rows[i++]);
          const count = Math.max(dels.length, adds.length);
          for (let k = 0; k < count; k++) {
            const d = dels[k];
            const a = adds[k];
            const rowEl = document.createElement("div");
            rowEl.className = "diff-s-row";

            const gL = document.createElement("span");
            gL.className = "diff-gutter";
            gL.textContent = d ? String(d.oldNo) : "";
            const cL = document.createElement("span");
            cL.className = d ? "diff-code diff-line-del" : "diff-code diff-s-empty";
            cL.textContent = d ? d.text : " ";

            const gR = document.createElement("span");
            gR.className = "diff-gutter";
            gR.textContent = a ? String(a.newNo) : "";
            const cR = document.createElement("span");
            cR.className = a ? "diff-code diff-line-add" : "diff-code diff-s-empty";
            cR.textContent = a ? a.text : " ";

            rowEl.append(gL, cL, gR, cR);
            wrap.appendChild(rowEl);
          }
          continue;
        }
        if (r.type === "ctx") {
          const rowEl = document.createElement("div");
          rowEl.className = "diff-s-row";
          const gL = document.createElement("span");
          gL.className = "diff-gutter";
          gL.textContent = String(r.oldNo);
          const cL = document.createElement("span");
          cL.className = "diff-code";
          cL.textContent = r.text || " ";
          const gR = document.createElement("span");
          gR.className = "diff-gutter";
          gR.textContent = String(r.newNo);
          const cR = document.createElement("span");
          cR.className = "diff-code";
          cR.textContent = r.text || " ";
          rowEl.append(gL, cL, gR, cR);
          wrap.appendChild(rowEl);
        } else {
          const banner = document.createElement("div");
          banner.className = `diff-banner-row diff-line-${r.type}`;
          banner.textContent = r.text || " ";
          wrap.appendChild(banner);
        }
        i++;
      }
      frag.appendChild(wrap);
      container.appendChild(frag);
      return;
    }

    // Unified Mode with Line Numbers
    for (const r of rows) {
      if (r.type === "add" || r.type === "del" || r.type === "ctx") {
        const rowEl = document.createElement("div");
        rowEl.className = "diff-u-row";
        const gOld = document.createElement("span");
        gOld.className = "diff-gutter";
        gOld.textContent = r.oldNo !== "" ? String(r.oldNo) : "";
        const gNew = document.createElement("span");
        gNew.className = "diff-gutter";
        gNew.textContent = r.newNo !== "" ? String(r.newNo) : "";
        const code = document.createElement("span");
        code.className = "diff-code" + (r.type === "add" ? " diff-line-add" : r.type === "del" ? " diff-line-del" : "");
        code.textContent = r.text || " ";
        rowEl.append(gOld, gNew, code);
        frag.appendChild(rowEl);
      } else {
        const banner = document.createElement("div");
        banner.className = `diff-banner-row${r.type !== "plain" ? " diff-line-" + r.type : ""}`;
        banner.textContent = r.text || " ";
        frag.appendChild(banner);
      }
    }
    container.appendChild(frag);
  }

  // ------------------------------------------------------------------------
  // Colored SVG Commit Graph Layout Engine (Sourcetree-style)
  // ------------------------------------------------------------------------
  function computeGraphRows(commits) {
    // lanes[i] holds { hash, color } for active expected parent commits
    let lanes = [];
    let nextColorIdx = 0;
    const pickColor = () => GRAPH_COLORS[nextColorIdx++ % GRAPH_COLORS.length];

    const rows = [];
    let maxCols = 1;

    for (const c of commits) {
      // Find first lane expecting this commit
      let col = lanes.findIndex((l) => l && l.hash === c.full_hash);
      let nodeColor;

      if (col === -1) {
        // New branch tip: find first empty slot or append
        col = lanes.findIndex((l) => l === null);
        nodeColor = pickColor();
        if (col === -1) {
          col = lanes.length;
          lanes.push({ hash: c.full_hash, color: nodeColor });
        } else {
          lanes[col] = { hash: c.full_hash, color: nodeColor };
        }
      } else {
        nodeColor = lanes[col].color;
      }

      // Incoming lines from previous row
      const incoming = [];
      for (let i = 0; i < lanes.length; i++) {
        if (!lanes[i]) continue;
        if (lanes[i].hash === c.full_hash) {
          incoming.push({ fromCol: i, toCol: col, color: lanes[i].color });
        } else {
          incoming.push({ fromCol: i, toCol: i, color: lanes[i].color });
        }
      }

      // Collapse duplicate lanes pointing to c.full_hash
      const nextLanes = lanes.map((l, idx) => (l && l.hash === c.full_hash && idx !== col ? null : l));

      // Outgoing lines to parents
      const outgoing = [];
      const parents = c.parents || [];

      if (parents.length === 0) {
        nextLanes[col] = null;
      } else {
        // First parent continues down the same lane unless already tracked
        const p0 = parents[0];
        const existingP0 = nextLanes.findIndex((l, idx) => idx !== col && l && l.hash === p0);
        if (existingP0 !== -1) {
          outgoing.push({ fromCol: col, toCol: existingP0, color: nodeColor });
          nextLanes[col] = null;
        } else {
          nextLanes[col] = { hash: p0, color: nodeColor };
          outgoing.push({ fromCol: col, toCol: col, color: nodeColor });
        }

        // Additional merge parents branch out to existing or new lanes
        for (let pIdx = 1; pIdx < parents.length; pIdx++) {
          const pHash = parents[pIdx];
          let targetCol = nextLanes.findIndex((l) => l && l.hash === pHash);
          if (targetCol !== -1) {
            outgoing.push({ fromCol: col, toCol: targetCol, color: nextLanes[targetCol].color });
          } else {
            const pColor = pickColor();
            targetCol = nextLanes.findIndex((l) => l === null);
            if (targetCol === -1) {
              targetCol = nextLanes.length;
              nextLanes.push({ hash: pHash, color: pColor });
            } else {
              nextLanes[targetCol] = { hash: pHash, color: pColor };
            }
            outgoing.push({ fromCol: col, toCol: targetCol, color: pColor });
          }
        }
      }

      // Pass-through lanes unaffected by this commit
      for (let i = 0; i < nextLanes.length; i++) {
        if (!nextLanes[i]) continue;
        if (i !== col && lanes[i] && lanes[i].hash === nextLanes[i].hash) {
          outgoing.push({ fromCol: i, toCol: i, color: nextLanes[i].color });
        }
      }

      // Trim trailing nulls
      while (nextLanes.length && nextLanes[nextLanes.length - 1] === null) nextLanes.pop();

      const rowWidthCols = Math.max(col + 1, lanes.length, nextLanes.length);
      if (rowWidthCols > maxCols) maxCols = rowWidthCols;

      const isHead = (c.refs || []).some((r) => r.kind === "head");
      rows.push({ commit: c, col, nodeColor, isHead, incoming, outgoing });
      lanes = nextLanes;
    }

    return { rows, maxCols: Math.min(maxCols, 10) };
  }

  function renderGraphSvg(row, maxCols) {
    const ROW_H = 34;
    const COL_W = 16;
    const PAD_X = 10;
    const width = Math.max(36, PAD_X * 2 + (maxCols - 1) * COL_W);
    const cy = ROW_H / 2;
    const xOf = (c) => PAD_X + c * COL_W;

    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("width", String(width));
    svg.setAttribute("height", String(ROW_H));
    svg.setAttribute("viewBox", `0 0 ${width} ${ROW_H}`);

    const drawCurve = (x1, y1, x2, y2, color) => {
      const path = document.createElementNS(svgNS, "path");
      if (x1 === x2) {
        path.setAttribute("d", `M ${x1} ${y1} L ${x2} ${y2}`);
      } else {
        const midY = (y1 + y2) / 2;
        path.setAttribute("d", `M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`);
      }
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", color);
      path.setAttribute("stroke-width", "2.2");
      path.setAttribute("stroke-linecap", "round");
      svg.appendChild(path);
    };

    for (const seg of row.incoming) {
      drawCurve(xOf(seg.fromCol), 0, xOf(seg.toCol), cy, seg.color);
    }
    for (const seg of row.outgoing) {
      drawCurve(xOf(seg.fromCol), cy, xOf(seg.toCol), ROW_H, seg.color);
    }

    const cx = xOf(row.col);
    if (row.isHead) {
      const ring = document.createElementNS(svgNS, "circle");
      ring.setAttribute("cx", String(cx));
      ring.setAttribute("cy", String(cy));
      ring.setAttribute("r", "7");
      ring.setAttribute("fill", "none");
      ring.setAttribute("stroke", row.nodeColor);
      ring.setAttribute("stroke-width", "1.6");
      ring.setAttribute("stroke-opacity", "0.55");
      svg.appendChild(ring);
    }

    const dot = document.createElementNS(svgNS, "circle");
    dot.setAttribute("cx", String(cx));
    dot.setAttribute("cy", String(cy));
    dot.setAttribute("r", row.isHead ? "4.6" : "4");
    dot.setAttribute("fill", row.nodeColor);
    dot.setAttribute("stroke", "var(--card)");
    dot.setAttribute("stroke-width", "1.5");
    svg.appendChild(dot);

    return svg;
  }

  // ------------------------------------------------------------------------
  // Repo Loading & Rendering
  // ------------------------------------------------------------------------
  function renderRepoSelect() {
    const sel = $("#repo-select");
    sel.innerHTML = "";
    if (!state.recentRepos.length) {
      sel.add(new Option("（尚未開啟專案）", ""));
      return;
    }
    for (const repo of state.recentRepos) {
      const opt = new Option(repo.name, repo.path);
      opt.title = repo.path;
      if (repo.path.toLowerCase() === state.currentRepo.toLowerCase()) opt.selected = true;
      sel.add(opt);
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
    state.selectedCommit = null;
    state.selectedStashRef = null;
    renderRepoSelect();
    setRepoControlsEnabled(true);
    switchView(state.activeView);
    await refreshRepo();
  }

  async function refreshRepo() {
    if (!state.currentRepo) return;
    const limit = Number($("#history-limit").value || 80);
    const scope = $("#history-scope").value || "all";
    const search = $("#history-search").value.trim();
    const author = $("#history-author").value.trim();

    const snap = await api().get_repo_snapshot(state.currentRepo, limit, scope, search, author);
    if (!snap.ok) {
      showToast(snap.error || "讀取專案狀態失敗", "error");
      return;
    }
    state.snapshot = snap;
    state.recentRepos = snap.recent_repos || state.recentRepos;
    renderRepoSelect();
    renderStatusAndChanges(snap.status);
    renderHistoryGraph(snap.commits);
    renderBranches(snap.local_branches, snap.remote_branches);
    renderStashes(snap.stashes);
    renderTags(snap.tags);
    renderBranchPopover(snap.local_branches, snap.remote_branches);
    if (snap.logs) renderConsoleLogs(snap.logs);
    setStatus(`已更新：${state.currentRepo}`);
  }

  // ------------------------------------------------------------------------
  // View 1: Changes (Conflicts / Staged / Unstaged)
  // ------------------------------------------------------------------------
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

    // Merge / Rebase banner
    const banner = $("#conflict-banner");
    const btnRebaseCont = $("#btn-rebase-continue");
    const abortLabel = $("#btn-abort-label");
    if (st.is_rebasing) {
      banner.hidden = false;
      btnRebaseCont.hidden = false;
      abortLabel.textContent = "取消 Rebase";
      $("#conflict-message").textContent =
        `Rebase 進行中（剩餘 ${st.conflicted_count} 個衝突）：解決並 Stage 衝突檔案後點「繼續 Rebase」，或按「取消 Rebase」還原。`;
    } else if (st.is_merging) {
      banner.hidden = false;
      btnRebaseCont.hidden = true;
      abortLabel.textContent = "取消合併 (Abort)";
      $("#conflict-message").textContent =
        st.conflicted_count > 0
          ? `合併衝突中（剩餘 ${st.conflicted_count} 個衝突檔案）：請在下方衝突區點選「採用我方 / 採用對方」或編輯解決後提交。`
          : "合併衝突已全部解決！請按「提交並推送」完成這次合併。";
      if (!$("#commit-message").value.trim()) {
        $("#commit-message").value = `Merge conflicts resolved on ${st.branch}`;
      }
    } else {
      banner.hidden = true;
    }

    const conflicted = st.conflicted || [];
    const staged = st.staged || [];
    const unstaged = st.unstaged || [];
    $("#nav-changes-badge").textContent = String(st.total_changes || 0);

    // 1. Conflicts Zone
    const confCard = $("#conflicts-card");
    confCard.hidden = conflicted.length === 0;
    $("#conflicts-count-title").textContent = `衝突檔案 (${conflicted.length})`;
    const confList = $("#conflicts-list");
    confList.innerHTML = "";
    for (const ch of conflicted) {
      confList.appendChild(buildFileRow(ch, "conflicted"));
    }

    // 2. Staged Zone
    $("#staged-count-title").textContent = `已暫存準備提交 — Staged (${staged.length})`;
    $("#btn-unstage-all").disabled = staged.length === 0;
    const stagedList = $("#staged-list");
    stagedList.innerHTML = "";
    if (!staged.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "尚無已暫存檔案（可點擊下方檔案的「＋」或「全部暫存」）";
      stagedList.appendChild(empty);
    } else {
      for (const ch of staged) stagedList.appendChild(buildFileRow(ch, "staged"));
    }

    // 3. Unstaged Zone
    $("#unstaged-count-title").textContent = `未暫存修改 — Unstaged (${unstaged.length})`;
    $("#btn-stage-all").disabled = unstaged.length === 0;
    const unstagedList = $("#unstaged-list");
    unstagedList.innerHTML = "";
    if (!unstaged.length) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "工作區乾淨，沒有未暫存的修改";
      unstagedList.appendChild(empty);
    } else {
      for (const ch of unstaged) unstagedList.appendChild(buildFileRow(ch, "unstaged"));
    }

    // Maintain or pick default selected file
    const allItems = [...conflicted, ...unstaged, ...staged];
    if (!allItems.length) {
      state.selectedFile = null;
      renderDiffEmpty("目前工作區很乾淨，沒有未提交的變更");
      return;
    }

    const match = state.selectedFile
      ? allItems.find((x) => x.path === state.selectedFile.path && x.scope === state.selectedFile.scope) ||
        allItems.find((x) => x.path === state.selectedFile.path)
      : null;
    state.selectedFile = match || allItems[0];
    highlightSelectedFileRow();
    loadSelectedFileDiff(state.selectedFile);
  }

  function buildFileRow(ch, scope) {
    const row = document.createElement("div");
    row.className = "file-row";
    row.dataset.path = ch.path;
    row.dataset.scope = scope;
    row.setAttribute("role", "option");

    const badge = document.createElement("span");
    badge.className = "status-badge";
    badge.dataset.kind = ch.status_label;
    badge.textContent = ch.status_label;

    const meta = document.createElement("div");
    meta.className = "file-meta";
    const nameEl = document.createElement("span");
    nameEl.className = "file-name truncate";
    nameEl.textContent = ch.name;
    nameEl.title = ch.path;
    meta.appendChild(nameEl);
    if (ch.dir || ch.orig_path) {
      const dirEl = document.createElement("span");
      dirEl.className = "file-dir truncate";
      dirEl.textContent = [ch.dir, ch.orig_path ? `原：${ch.orig_path}` : ""].filter(Boolean).join(" • ");
      meta.appendChild(dirEl);
    }

    const actions = document.createElement("div");
    actions.className = "file-row-actions";

    if (scope === "conflicted") {
      const bOurs = document.createElement("button");
      bOurs.type = "button";
      bOurs.className = "btn btn-outline btn-2xs";
      bOurs.textContent = "採用我方";
      bOurs.title = "保留目前分支版本並標記已解決 (checkout --ours)";
      bOurs.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`採用我方版本解決 ${ch.name}`, () => api().resolve_conflict(state.currentRepo, ch.path, "ours"), {
          successMsg: `已採用我方版本並標記解決：${ch.name}`,
        });
      });

      const bTheirs = document.createElement("button");
      bTheirs.type = "button";
      bTheirs.className = "btn btn-outline btn-2xs";
      bTheirs.textContent = "採用對方";
      bTheirs.title = "採用合併來源版本並標記已解決 (checkout --theirs)";
      bTheirs.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`採用對方版本解決 ${ch.name}`, () => api().resolve_conflict(state.currentRepo, ch.path, "theirs"), {
          successMsg: `已採用對方版本並標記解決：${ch.name}`,
        });
      });

      const bMark = document.createElement("button");
      bMark.type = "button";
      bMark.className = "btn btn-success btn-2xs";
      bMark.textContent = "已解決";
      bMark.title = "手動編輯完成後標記已解決 (git add)";
      bMark.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`標記衝突已解決 ${ch.name}`, () => api().stage_file(state.currentRepo, ch.path));
      });
      actions.append(bOurs, bTheirs, bMark);
    } else if (scope === "staged") {
      const bUnstage = document.createElement("button");
      bUnstage.type = "button";
      bUnstage.className = "btn btn-outline btn-2xs";
      bUnstage.textContent = "−";
      bUnstage.title = "移回 Unstaged (Unstage)";
      bUnstage.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`取消暫存 ${ch.name}`, () => api().unstage_file(state.currentRepo, ch.path));
      });
      actions.appendChild(bUnstage);
    } else {
      const bStage = document.createElement("button");
      bStage.type = "button";
      bStage.className = "btn btn-primary btn-2xs";
      bStage.textContent = "＋";
      bStage.title = "加入 Staged 準備提交 (Stage)";
      bStage.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`暫存 ${ch.name}`, () => api().stage_file(state.currentRepo, ch.path));
      });
      actions.appendChild(bStage);
    }

    if (scope === "staged" || scope === "unstaged") {
      row.setAttribute("draggable", "true");
      const grip = document.createElement("span");
      grip.className = "drag-grip";
      grip.setAttribute("aria-hidden", "true");
      grip.textContent = "⋮⋮";
      grip.title = scope === "staged" ? "拖曳到 Unstaged 區以取消暫存" : "拖曳到 Staged 區以暫存";
      row.append(grip, badge, meta, actions);

      row.addEventListener("dragstart", (e) => {
        if (e.target.closest("button")) {
          e.preventDefault();
          return;
        }
        row.classList.add("is-dragging");
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData(
          "application/x-teamgit-file",
          JSON.stringify({ path: ch.path, name: ch.name, scope })
        );
      });
      row.addEventListener("dragend", () => {
        row.classList.remove("is-dragging");
        for (const z of $$(".zone-card.drop-active")) z.classList.remove("drop-active");
      });
    } else {
      row.append(badge, meta, actions);
    }

    row.addEventListener("click", () => {
      state.selectedFile = ch;
      highlightSelectedFileRow();
      loadSelectedFileDiff(ch);
    });
    return row;
  }

  function highlightSelectedFileRow() {
    for (const r of $$("#view-changes .file-row")) {
      const isSel =
        state.selectedFile && r.dataset.path === state.selectedFile.path && r.dataset.scope === state.selectedFile.scope;
      r.setAttribute("aria-selected", String(Boolean(isSel)));
    }
  }

  function renderDiffEmpty(msg) {
    state.currentDiffText = "";
    $("#diff-scope-pill").hidden = true;
    $("#diff-filename").textContent = msg;
    $("#diff-delta").hidden = true;
    $("#btn-open-file").disabled = true;
    $("#btn-ignore-file").disabled = true;
    $("#btn-discard-file").disabled = true;
    $("#diff-viewer").innerHTML = "";
  }

  async function loadSelectedFileDiff(ch) {
    if (!ch || !state.currentRepo) {
      renderDiffEmpty("請點選左側檔案查看程式碼差異 (Diff)");
      return;
    }
    const scopePill = $("#diff-scope-pill");
    scopePill.textContent = ch.scope === "staged" ? "Staged" : ch.scope === "conflicted" ? "衝突" : "Unstaged";
    scopePill.hidden = false;

    $("#diff-filename").textContent = ch.path;
    $("#btn-open-file").disabled = false;
    $("#btn-ignore-file").disabled = false;
    $("#btn-discard-file").disabled = false;

    const res = await api().get_file_diff(state.currentRepo, ch.path, ch.scope, ch.is_untracked);
    state.currentDiffText = res.diff || "";
    const delta = $("#diff-delta");
    if (res.adds || res.dels) {
      delta.innerHTML = `<span class="delta-add">+${res.adds}</span><span class="delta-del">-${res.dels}</span>`;
      delta.hidden = false;
    } else {
      delta.hidden = true;
    }
    renderDiff($("#diff-viewer"), state.currentDiffText, state.diffMode);
  }

  // ------------------------------------------------------------------------
  // View 2: History with Colored SVG Graph & Commit Inspector
  // ------------------------------------------------------------------------
  function renderHistoryGraph(commits) {
    const tbody = $("#history-body");
    tbody.innerHTML = "";

    if (!commits || !commits.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "empty-state";
      td.textContent = "查無符合條件的提交紀錄";
      tr.appendChild(td);
      tbody.appendChild(tr);
      clearCommitInspector();
      return;
    }

    const { rows, maxCols } = computeGraphRows(commits);
    const prevHash = state.selectedCommit?.full_hash;
    let selectedRowEl = null;
    let selectedCommitObj = null;

    rows.forEach((row, idx) => {
      const c = row.commit;
      const tr = document.createElement("tr");
      const isSelected = prevHash ? prevHash === c.full_hash : idx === 0;
      tr.setAttribute("aria-selected", String(isSelected));
      tr.style.cursor = "pointer";

      const tdGraph = document.createElement("td");
      tdGraph.className = "graph-cell";
      tdGraph.appendChild(renderGraphSvg(row, maxCols));

      const tdSubj = document.createElement("td");
      const subWrap = document.createElement("div");
      subWrap.className = "subject-cell";
      for (const ref of c.refs || []) {
        const pill = document.createElement("span");
        pill.className = `ref-badge ref-badge-${ref.kind}`;
        pill.textContent = ref.kind === "tag" ? `Tag: ${ref.name}` : ref.name;
        subWrap.appendChild(pill);
      }
      const subjText = document.createElement("span");
      subjText.className = "truncate";
      subjText.textContent = c.subject;
      subjText.title = c.subject;
      subWrap.appendChild(subjText);
      tdSubj.appendChild(subWrap);

      const tdHash = document.createElement("td");
      tdHash.className = "cell-hash";
      tdHash.textContent = c.short_hash;

      const tdAuthor = document.createElement("td");
      tdAuthor.className = "cell-muted";
      tdAuthor.textContent = c.author;

      const tdDate = document.createElement("td");
      tdDate.className = "cell-muted";
      tdDate.textContent = `${c.short_date} (${c.rel_date})`;

      tr.append(tdGraph, tdSubj, tdHash, tdAuthor, tdDate);
      tr.addEventListener("click", () => selectHistoryCommit(c, tr));
      tbody.appendChild(tr);

      if (isSelected) {
        selectedRowEl = tr;
        selectedCommitObj = c;
      }
    });

    if (selectedCommitObj) {
      selectHistoryCommit(selectedCommitObj, selectedRowEl);
    }
  }

  function clearCommitInspector() {
    state.selectedCommit = null;
    state.selectedCommitDiffText = "";
    $("#inspector-hash").textContent = "";
    $("#inspector-subject").textContent = "點選上方任一 Commit 查看變更與操作";
    for (const btn of $$("#commit-action-bar button")) btn.disabled = true;
    $("#commit-files-list").innerHTML = "";
    $("#commit-detail-viewer").innerHTML = "";
  }

  async function selectHistoryCommit(commit, clickedTr) {
    state.selectedCommit = commit;
    for (const r of $$("#history-body tr")) r.setAttribute("aria-selected", String(r === clickedTr));
    $("#inspector-hash").textContent = commit.short_hash;
    $("#inspector-subject").textContent = commit.subject;
    for (const btn of $$("#commit-action-bar button")) btn.disabled = false;

    const res = await api().get_commit_details(state.currentRepo, commit.full_hash);
    state.selectedCommitDiffText = res.details || "";

    const filesList = $("#commit-files-list");
    filesList.innerHTML = "";

    const allBtn = document.createElement("button");
    allBtn.type = "button";
    allBtn.className = "commit-file-btn";
    allBtn.setAttribute("aria-selected", "true");
    allBtn.textContent = `全部變更 (${(res.files || []).length} 檔)`;
    allBtn.addEventListener("click", () => {
      for (const b of $$("#commit-files-list .commit-file-btn")) b.setAttribute("aria-selected", String(b === allBtn));
      state.selectedCommitDiffText = res.details || "";
      renderDiff($("#commit-detail-viewer"), state.selectedCommitDiffText, state.diffMode);
    });
    filesList.appendChild(allBtn);

    for (const f of res.files || []) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "commit-file-btn";
      const badge = document.createElement("span");
      badge.className = "status-badge";
      badge.style.inlineSize = "38px";
      badge.style.blockSize = "18px";
      badge.dataset.kind = f.status;
      badge.textContent = f.status;
      const pSpan = document.createElement("span");
      pSpan.className = "truncate";
      pSpan.textContent = f.path;
      pSpan.title = f.path;
      btn.append(badge, pSpan);
      btn.addEventListener("click", async () => {
        for (const b of $$("#commit-files-list .commit-file-btn")) b.setAttribute("aria-selected", String(b === btn));
        const fd = await api().get_commit_file_diff(state.currentRepo, commit.full_hash, f.path);
        state.selectedCommitDiffText = fd.diff || "";
        renderDiff($("#commit-detail-viewer"), state.selectedCommitDiffText, state.diffMode);
      });
      filesList.appendChild(btn);
    }

    renderDiff($("#commit-detail-viewer"), state.selectedCommitDiffText, state.diffMode);
  }

  // ------------------------------------------------------------------------
  // View 3: Branches & Checkout Popover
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
            `拉取並 Checkout ${b.name}`,
            () => api().checkout_branch(state.currentRepo, b.name, true),
            { successMsg: `已拉取並切換至：${b.name}` }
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
    const curBranch = state.snapshot?.status?.branch || "";
    const localBody = $("#local-branches-body");
    localBody.innerHTML = "";

    for (const b of localBranches) {
      const tr = document.createElement("tr");
      tr.className = "branch-row-draggable";
      tr.setAttribute("draggable", "true");
      tr.dataset.branchName = b.name;

      tr.addEventListener("dragstart", (e) => {
        if (e.target.closest("button")) {
          e.preventDefault();
          return;
        }
        tr.classList.add("is-dragging");
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("application/x-teamgit-branch", JSON.stringify({ name: b.name }));
      });
      tr.addEventListener("dragend", () => {
        tr.classList.remove("is-dragging");
        for (const row of $$(".branch-drop-target")) row.classList.remove("branch-drop-target");
      });
      tr.addEventListener("dragover", (e) => {
        if (!e.dataTransfer.types.includes("application/x-teamgit-branch")) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
        tr.classList.add("branch-drop-target");
      });
      tr.addEventListener("dragleave", () => tr.classList.remove("branch-drop-target"));
      tr.addEventListener("drop", (e) => {
        tr.classList.remove("branch-drop-target");
        const raw = e.dataTransfer.getData("application/x-teamgit-branch");
        if (!raw) return;
        e.preventDefault();
        try {
          const payload = JSON.parse(raw);
          if (payload.name && payload.name !== b.name) {
            openMergeDialog(payload.name, b.name);
          }
        } catch {}
      });

      const tdName = document.createElement("td");
      tdName.style.fontWeight = b.is_current ? "700" : "500";
      if (b.is_current) tdName.style.color = "var(--primary)";
      const grip = document.createElement("span");
      grip.className = "branch-grip";
      grip.setAttribute("aria-hidden", "true");
      grip.textContent = "⋮⋮";
      grip.title = "拖曳此分支到另一個分支列即可開啟合併精靈";
      tdName.append(grip, document.createTextNode(b.name));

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
        runAction(`Checkout 至 ${b.name}`, () => api().checkout_branch(state.currentRepo, b.name, false), {
          successMsg: `已切換至分支：${b.name}`,
        })
      );
      wrap.appendChild(btnCo);

      const btnRename = document.createElement("button");
      btnRename.type = "button";
      btnRename.className = "btn btn-outline btn-xs";
      btnRename.textContent = "改名";
      btnRename.addEventListener("click", () => {
        state.renameTargetBranch = b.name;
        $("#rename-branch-input").value = b.name;
        $("#rename-dialog").showModal();
        $("#rename-branch-input").select();
      });
      wrap.appendChild(btnRename);

      if (!b.is_current) {
        const btnMerge = document.createElement("button");
        btnMerge.type = "button";
        btnMerge.className = "btn btn-outline btn-xs";
        btnMerge.textContent = "合併";
        btnMerge.addEventListener("click", async () => {
          const ok = await askConfirm("確認合併分支", `確定要將「${b.name}」合併到目前分支「${curBranch}」嗎？`, "確定合併", false);
          if (!ok) return;
          await runAction(`合併 ${b.name} 到 ${curBranch}`, () => api().merge_branch(state.currentRepo, b.name), {
            successMsg: `已將 ${b.name} 合併進 ${curBranch}`,
          });
        });

        const btnRebase = document.createElement("button");
        btnRebase.type = "button";
        btnRebase.className = "btn btn-outline btn-xs";
        btnRebase.textContent = "Rebase";
        btnRebase.title = `將目前分支 ${curBranch} 變基到 ${b.name} 之上`;
        btnRebase.addEventListener("click", async () => {
          const ok = await askConfirm(
            "確認執行 Rebase（變基）",
            `確定要將目前分支「${curBranch}」的提交重播到「${b.name}」之上嗎？`,
            "執行 Rebase",
            false
          );
          if (!ok) return;
          await runAction(`Rebase ${curBranch} onto ${b.name}`, () => api().rebase_branch(state.currentRepo, b.name), {
            successMsg: `已完成 Rebase 到 ${b.name}`,
          });
        });

        const btnDel = document.createElement("button");
        btnDel.type = "button";
        btnDel.className = "btn btn-danger btn-xs";
        btnDel.textContent = "刪除";
        btnDel.addEventListener("click", async () => {
          const ok = await askConfirm("確認刪除分支", `確定要刪除本機分支「${b.name}」嗎？`, "刪除分支", true);
          if (!ok) return;
          const res = await runAction(`刪除分支 ${b.name}`, () => api().delete_branch(state.currentRepo, b.name, false));
          if (res && !res.ok && res.not_fully_merged) {
            const force = await askConfirm(
              "分支尚未完全合併",
              `分支「${b.name}」仍有尚未合併的提交，確定要強制刪除 (-D) 嗎？`,
              "強制刪除",
              true
            );
            if (force) {
              await runAction(`強制刪除分支 ${b.name}`, () => api().delete_branch(state.currentRepo, b.name, true), {
                successMsg: `已強制刪除分支 ${b.name}`,
              });
            }
          }
        });
        wrap.append(btnMerge, btnRebase, btnDel);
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
      td.textContent = "尚無遠端分支（可按「抓取遠端分支 (Fetch)」更新）";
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
      const wrap = document.createElement("div");
      wrap.className = "row-actions";

      const btnCo = document.createElement("button");
      btnCo.type = "button";
      btnCo.className = "btn btn-primary btn-xs";
      btnCo.textContent = "拉取並 Checkout";
      btnCo.addEventListener("click", () =>
        runAction(`拉取並 Checkout ${b.name}`, () => api().checkout_branch(state.currentRepo, b.name, true), {
          successMsg: `已拉取並切換至 ${b.name}`,
        })
      );

      const btnDelRem = document.createElement("button");
      btnDelRem.type = "button";
      btnDelRem.className = "btn btn-danger btn-xs";
      btnDelRem.textContent = "刪除遠端";
      btnDelRem.addEventListener("click", async () => {
        const ok = await askConfirm(
          "確認刪除遠端分支",
          `確定要從遠端伺服器／共用資料夾永久刪除分支「${b.name}」嗎？`,
          "刪除遠端分支",
          true
        );
        if (!ok) return;
        await runAction(`刪除遠端分支 ${b.name}`, () => api().delete_remote_branch(state.currentRepo, b.name), {
          successMsg: `已刪除遠端分支 ${b.name}`,
        });
      });

      wrap.append(btnCo, btnDelRem);
      tdAct.appendChild(wrap);
      tr.append(tdName, tdHash, tdSubj, tdAct);
      remoteBody.appendChild(tr);
    }
  }

  // ------------------------------------------------------------------------
  // View 4: Full Stash Manager
  // ------------------------------------------------------------------------
  function renderStashes(stashes) {
    const list = stashes || [];
    $("#nav-stashes-badge").textContent = String(list.length);
    $("#stashes-count-title").textContent = `已儲存的暫存 (${list.length})`;
    const container = $("#stashes-list");
    container.innerHTML = "";

    if (!list.length) {
      state.selectedStashRef = null;
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.textContent = "目前沒有任何暫存紀錄。有未提交修改時可在上方輸入名稱並儲存！";
      container.appendChild(empty);
      $("#stash-diff-title").textContent = "點選左側 Stash 預覽暫存的程式碼差異";
      $("#stash-diff-delta").hidden = true;
      $("#stash-diff-viewer").innerHTML = "";
      return;
    }

    if (!state.selectedStashRef || !list.some((s) => s.ref === state.selectedStashRef)) {
      state.selectedStashRef = list[0].ref;
    }

    for (const s of list) {
      const row = document.createElement("div");
      row.className = "stash-row";
      row.setAttribute("aria-selected", String(s.ref === state.selectedStashRef));

      const meta = document.createElement("div");
      meta.className = "stash-meta";
      const refEl = document.createElement("span");
      refEl.className = "stash-ref";
      refEl.textContent = `${s.ref}  •  ${s.rel_date}`;
      const msgEl = document.createElement("span");
      msgEl.className = "stash-msg truncate";
      msgEl.textContent = s.message;
      msgEl.title = s.message;
      meta.append(refEl, msgEl);

      const acts = document.createElement("div");
      acts.className = "row-actions";

      const bApply = document.createElement("button");
      bApply.type = "button";
      bApply.className = "btn btn-outline btn-xs";
      bApply.textContent = "套用";
      bApply.title = "套用到工作區並保留此 Stash (Apply)";
      bApply.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`套用暫存 ${s.ref}`, () => api().stash_apply(state.currentRepo, s.ref), {
          successMsg: `已套用暫存：${s.ref}`,
        });
      });

      const bPop = document.createElement("button");
      bPop.type = "button";
      bPop.className = "btn btn-primary btn-xs";
      bPop.textContent = "Pop";
      bPop.title = "套用到工作區並從清單移除 (Pop)";
      bPop.addEventListener("click", (e) => {
        e.stopPropagation();
        runAction(`Pop 取回暫存 ${s.ref}`, () => api().stash_pop(state.currentRepo, s.ref), {
          successMsg: `已取回並移除暫存：${s.ref}`,
        });
      });

      const bDrop = document.createElement("button");
      bDrop.type = "button";
      bDrop.className = "btn btn-danger btn-xs";
      bDrop.textContent = "刪除";
      bDrop.addEventListener("click", async (e) => {
        e.stopPropagation();
        const ok = await askConfirm("確認刪除暫存", `確定要永久刪除 ${s.ref} (${s.message}) 嗎？`, "刪除 Stash", true);
        if (!ok) return;
        await runAction(`刪除暫存 ${s.ref}`, () => api().stash_drop(state.currentRepo, s.ref), {
          successMsg: `已刪除暫存：${s.ref}`,
        });
      });

      acts.append(bApply, bPop, bDrop);
      row.append(meta, acts);
      row.addEventListener("click", () => {
        state.selectedStashRef = s.ref;
        for (const r of $$("#stashes-list .stash-row")) r.setAttribute("aria-selected", String(r === row));
        loadStashDiff(s);
      });
      container.appendChild(row);
    }

    const active = list.find((s) => s.ref === state.selectedStashRef) || list[0];
    loadStashDiff(active);
  }

  async function loadStashDiff(stash) {
    if (!stash || !state.currentRepo) return;
    $("#stash-diff-title").textContent = `${stash.ref} — ${stash.message}`;
    const res = await api().get_stash_diff(state.currentRepo, stash.ref);
    const delta = $("#stash-diff-delta");
    if (res.adds || res.dels) {
      delta.innerHTML = `<span class="delta-add">+${res.adds}</span><span class="delta-del">-${res.dels}</span>`;
      delta.hidden = false;
    } else {
      delta.hidden = true;
    }
    renderDiff($("#stash-diff-viewer"), res.diff || "", state.diffMode);
  }

  // ------------------------------------------------------------------------
  // View 5: Tag Manager
  // ------------------------------------------------------------------------
  function renderTags(tags) {
    const list = tags || [];
    $("#nav-tags-badge").textContent = String(list.length);
    $("#tags-count-title").textContent = `版本標籤清單 (${list.length})`;
    const tbody = $("#tags-body");
    tbody.innerHTML = "";

    if (!list.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.className = "empty-state";
      td.textContent = "目前尚未建立任何版本標籤，點上方「建立新標籤」可標記發版節點（如 v1.0.0）";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }

    for (const t of list) {
      const tr = document.createElement("tr");
      const tdName = document.createElement("td");
      const pill = document.createElement("span");
      pill.className = "ref-badge ref-badge-tag";
      pill.textContent = t.name;
      tdName.appendChild(pill);

      const tdHash = document.createElement("td");
      tdHash.className = "cell-hash";
      tdHash.textContent = t.commit_hash;

      const tdDate = document.createElement("td");
      tdDate.className = "cell-muted";
      tdDate.textContent = t.date;

      const tdSubj = document.createElement("td");
      tdSubj.textContent = t.subject;

      const tdAct = document.createElement("td");
      tdAct.className = "col-actions";
      const wrap = document.createElement("div");
      wrap.className = "row-actions";

      const bCo = document.createElement("button");
      bCo.type = "button";
      bCo.className = "btn btn-outline btn-xs";
      bCo.textContent = "Checkout";
      bCo.addEventListener("click", () =>
        runAction(`Checkout 標籤 ${t.name}`, () => api().checkout_commit(state.currentRepo, t.name), {
          successMsg: `已檢出至標籤：${t.name}`,
        })
      );

      const bDel = document.createElement("button");
      bDel.type = "button";
      bDel.className = "btn btn-danger btn-xs";
      bDel.textContent = "刪除";
      bDel.addEventListener("click", async () => {
        const ok = await askConfirm("確認刪除標籤", `確定要刪除本機標籤「${t.name}」嗎？`, "刪除標籤", true);
        if (!ok) return;
        await runAction(`刪除標籤 ${t.name}`, () => api().delete_tag(state.currentRepo, t.name), {
          successMsg: `已刪除標籤：${t.name}`,
        });
      });

      wrap.append(bCo, bDel);
      tdAct.appendChild(wrap);
      tr.append(tdName, tdHash, tdDate, tdSubj, tdAct);
      tbody.appendChild(tr);
    }
  }

  function renderConsoleLogs(logs) {
    const out = $("#console-output");
    out.textContent = (logs || []).join("\n");
    out.scrollTop = out.scrollHeight;
  }

  // ------------------------------------------------------------------------
  // Commit & Wizard Flows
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

    const amend = $("#chk-amend").checked;
    const msg = $("#commit-message").value.trim();
    if (!msg) {
      showToast("請輸入 Commit 提交說明。", "error");
      $("#commit-message").focus();
      return;
    }

    const st = state.snapshot?.status;
    let autoStageAll = false;
    if (!amend && !st?.is_merging && (st?.staged || []).length === 0) {
      if ((st?.unstaged || []).length === 0) {
        showToast("目前沒有任何可提交的檔案。", "error");
        return;
      }
      const ok = await askConfirm(
        "Staged 區目前是空的",
        `目前有 ${st.unstaged.length} 個檔案還在 Unstaged 區尚未暫存。\n要自動「全部暫存 (Stage All)」並直接提交嗎？`,
        "全部暫存並提交",
        false
      );
      if (!ok) return;
      autoStageAll = true;
    }

    const label = amend
      ? pushAfter
        ? "修改上次提交並推送 (Amend & Push)"
        : "修改上次提交 (Amend)"
      : pushAfter
        ? "提交並推送 (Commit & Push)"
        : "提交 (Commit)";

    const res = await runAction(
      label,
      () => api().commit_staged(state.currentRepo, msg, amend, pushAfter, autoStageAll),
      { successMsg: pushAfter ? "已提交並推送到團隊共用資料夾！" : "本機 Commit 成功！" }
    );
    if (res?.ok) {
      $("#commit-message").value = "";
      $("#chk-amend").checked = false;
    }
  }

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
    $$("#wizard-dialog .tab-btn").forEach((tab, i) => {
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
      const opt = new Option(b, b);
      if (b === cur) opt.selected = true;
      sel.add(opt);
    }
    $("#azure-dialog").showModal();
  }

  function openMergeDialog(preselectSrc = "", preselectDst = "") {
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
    const defaultDst =
      preselectDst && names.includes(preselectDst)
        ? preselectDst
        : names.includes("main")
          ? "main"
          : names.includes("master")
            ? "master"
            : cur;
    dstSel.value = defaultDst;
    srcSel.value =
      preselectSrc && names.includes(preselectSrc) && preselectSrc !== defaultDst
        ? preselectSrc
        : cur !== defaultDst
          ? cur
          : names.find((n) => n !== defaultDst) || names[0];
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

  function openNewBranchDialog(defaultBase = "") {
    if (!state.snapshot) return;
    const cur = state.snapshot.status.branch || "HEAD";
    const dl = $("#branch-base-datalist");
    dl.innerHTML = "";
    for (const b of state.snapshot.local_branches || []) {
      const opt = document.createElement("option");
      opt.value = b.name;
      dl.appendChild(opt);
    }
    $("#new-branch-base").value = defaultBase || cur;
    $("#new-branch-name").value = "";
    $("#new-branch-dialog").showModal();
    $("#new-branch-name").focus();
  }

  function openTagDialog(target = "HEAD") {
    $("#tag-name-input").value = "";
    $("#tag-target-input").value = target || "HEAD";
    $("#tag-msg-input").value = "";
    $("#tag-dialog").showModal();
    $("#tag-name-input").focus();
  }

  // ------------------------------------------------------------------------
  // Event Binding
  // ------------------------------------------------------------------------
  function bindEvents() {
    for (const btn of $$(".nav-item[data-view]")) {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    }

    $("#repo-select").addEventListener("change", (e) => {
      if (e.target.value) openRepoPath(e.target.value);
    });

    const pickAndOpenRepo = async () => {
      const res = await api().pick_folder(state.currentRepo || "");
      if (res.ok && res.path) await openRepoPath(res.path);
    };
    $("#btn-open-repo").addEventListener("click", pickAndOpenRepo);
    $("#btn-welcome-open").addEventListener("click", pickAndOpenRepo);

    $("#btn-open-wizard-sm").addEventListener("click", () => openSetupWizard(0));
    $("#btn-wizard-nav").addEventListener("click", () => openSetupWizard(0));
    $("#btn-welcome-wizard").addEventListener("click", () => openSetupWizard(0));
    $("#btn-azure-nav").addEventListener("click", openAzureDialog);

    $("#btn-theme-toggle").addEventListener("click", toggleTheme);
    $("#btn-toggle-console").addEventListener("click", () => {
      const drawer = $("#console-drawer");
      drawer.hidden = !drawer.hidden;
      $("#resizer-console-h").hidden = drawer.hidden;
      $("#console-toggle-label").textContent = drawer.hidden ? "顯示指令紀錄" : "隱藏指令紀錄";
    });
    $("#btn-clear-logs").addEventListener("click", async () => {
      await api().clear_logs();
      $("#console-output").textContent = "";
    });

    // Topbar actions & dev quick tools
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
    $("#btn-open-terminal").addEventListener("click", () => api().open_terminal(state.currentRepo));
    $("#btn-open-explorer").addEventListener("click", () => api().reveal_in_explorer(state.currentRepo, ""));
    $("#btn-refresh").addEventListener("click", () => refreshRepo());

    // Branch Popover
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

    // Stage All / Unstage All / Amend
    $("#btn-stage-all").addEventListener("click", () =>
      runAction("全部暫存 (Stage All)", () => api().stage_all(state.currentRepo))
    );
    $("#btn-unstage-all").addEventListener("click", () =>
      runAction("全部取消暫存 (Unstage All)", () => api().unstage_all(state.currentRepo))
    );
    $("#chk-amend").addEventListener("change", async (e) => {
      if (e.target.checked && !$("#commit-message").value.trim() && state.currentRepo) {
        const res = await api().get_last_commit_message(state.currentRepo);
        if (res.ok && res.message) $("#commit-message").value = res.message;
      }
    });

    // Diff Mode Toggle (Unified / Split)
    for (const seg of $$("[data-diff-mode]")) {
      seg.addEventListener("click", () => {
        state.diffMode = seg.dataset.diffMode;
        for (const s of $$("[data-diff-mode]")) s.setAttribute("aria-pressed", String(s === seg));
        if (state.currentDiffText) renderDiff($("#diff-viewer"), state.currentDiffText, state.diffMode);
        if (state.selectedCommitDiffText) renderDiff($("#commit-detail-viewer"), state.selectedCommitDiffText, state.diffMode);
      });
    }

    // Commit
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
    $("#btn-ignore-file").addEventListener("click", async () => {
      if (!state.selectedFile) return;
      const p = state.selectedFile.path;
      const ok = await askConfirm("加入 .gitignore", `確定要將「${p}」加入本專案的 .gitignore 忽略名單嗎？`, "加入忽略", false);
      if (!ok) return;
      await runAction(`加入 .gitignore (${p})`, () => api().add_to_gitignore(state.currentRepo, p), {
        successMsg: `已將 ${p} 加入 .gitignore`,
      });
    });
    $("#btn-discard-file").addEventListener("click", async () => {
      if (!state.selectedFile) return;
      const ch = state.selectedFile;
      const action = ch.is_untracked ? "永久刪除此未追蹤的新檔案" : "還原此檔案的所有未提交修改";
      const ok = await askConfirm("確認還原變更", `確定要${action}嗎？此操作無法復原！\n\n檔案：${ch.path}`, "確定還原", true);
      if (!ok) return;
      await runAction(`還原檔案 ${ch.path}`, () => api().discard_file(state.currentRepo, ch.path, ch.is_untracked), {
        successMsg: `已還原：${ch.path}`,
      });
    });

    // Merge / Rebase Banner buttons
    $("#btn-rebase-continue").addEventListener("click", () =>
      runAction("繼續 Rebase", () => api().rebase_continue(state.currentRepo), {
        successMsg: "Rebase 已繼續完成！",
      })
    );
    $("#btn-abort-merge").addEventListener("click", async () => {
      const isRebasing = Boolean(state.snapshot?.status?.is_rebasing);
      const label = isRebasing ? "取消 Rebase" : "取消合併 (Abort)";
      const ok = await askConfirm(`確認${label}`, `確定要放棄目前的進度並回到操作前的狀態嗎？`, label, true);
      if (!ok) return;
      await runAction(
        label,
        () => (isRebasing ? api().rebase_abort(state.currentRepo) : api().abort_merge(state.currentRepo)),
        { successMsg: `已${label}並還原。` }
      );
    });

    // History Filters & Commit Actions
    $("#btn-history-search").addEventListener("click", () => refreshRepo());
    $("#history-scope").addEventListener("change", () => refreshRepo());
    $("#history-limit").addEventListener("change", () => refreshRepo());
    $("#history-search").addEventListener("keydown", (e) => { if (e.key === "Enter") refreshRepo(); });
    $("#history-author").addEventListener("keydown", (e) => { if (e.key === "Enter") refreshRepo(); });

    $("#btn-commit-branch").addEventListener("click", () => {
      if (state.selectedCommit) openNewBranchDialog(state.selectedCommit.short_hash);
    });
    $("#btn-commit-tag").addEventListener("click", () => {
      if (state.selectedCommit) openTagDialog(state.selectedCommit.short_hash);
    });
    $("#btn-commit-cherry").addEventListener("click", async () => {
      const c = state.selectedCommit;
      if (!c) return;
      const ok = await askConfirm(
        "確認 Cherry-pick 挑揀提交",
        `要將 Commit ${c.short_hash}「${c.subject}」的變更套用到目前分支嗎？`,
        "執行 Cherry-pick",
        false
      );
      if (!ok) return;
      await runAction(`Cherry-pick ${c.short_hash}`, () => api().cherry_pick(state.currentRepo, c.full_hash), {
        successMsg: `已將 ${c.short_hash} 套用到目前分支！`,
      });
    });
    $("#btn-commit-revert").addEventListener("click", async () => {
      const c = state.selectedCommit;
      if (!c) return;
      const ok = await askConfirm(
        "確認 Revert 還原提交",
        `要建立一個新的反向 Commit 來撤銷 ${c.short_hash}「${c.subject}」的變更嗎？（安全、不改寫歷史）`,
        "執行 Revert",
        false
      );
      if (!ok) return;
      await runAction(`Revert ${c.short_hash}`, () => api().revert_commit(state.currentRepo, c.full_hash), {
        successMsg: `已建立反向提交還原 ${c.short_hash}！`,
      });
    });
    $("#btn-commit-reset").addEventListener("click", () => {
      const c = state.selectedCommit;
      if (!c) return;
      state.resetTargetCommit = c;
      $("#reset-target-desc").textContent = `目標：${c.short_hash} — ${c.subject}`;
      $("#reset-dialog").showModal();
    });
    $("#btn-confirm-reset").addEventListener("click", async () => {
      const c = state.resetTargetCommit;
      if (!c) return;
      const mode = document.querySelector('input[name="reset-mode"]:checked')?.value || "mixed";
      $("#reset-dialog").close();
      await runAction(
        `Reset (${mode}) 至 ${c.short_hash}`,
        () => api().reset_to_commit(state.currentRepo, c.full_hash, mode),
        { successMsg: `已將目前分支 Reset (${mode}) 至 ${c.short_hash}` }
      );
    });
    $("#btn-commit-copy").addEventListener("click", async () => {
      if (!state.selectedCommit) return;
      try {
        await navigator.clipboard.writeText(state.selectedCommit.full_hash);
        showToast(`已複製 Hash：${state.selectedCommit.short_hash}`, "success");
      } catch {
        showToast(`Hash：${state.selectedCommit.full_hash}`, "info");
      }
    });

    // Branches view actions
    $("#btn-merge-wizard").addEventListener("click", () => openMergeDialog());
    $("#btn-new-branch").addEventListener("click", () => openNewBranchDialog());
    $("#btn-fetch").addEventListener("click", () =>
      runAction("抓取遠端分支 (Fetch)", () => api().fetch(state.currentRepo), {
        successMsg: "已更新遠端分支清單！",
      })
    );
    $("#btn-confirm-rename").addEventListener("click", async () => {
      const newName = $("#rename-branch-input").value.trim();
      if (!newName || !state.renameTargetBranch) return;
      $("#rename-dialog").close();
      await runAction(
        `重新命名分支 ${state.renameTargetBranch} → ${newName}`,
        () => api().rename_branch(state.currentRepo, state.renameTargetBranch, newName),
        { successMsg: `已將分支改名為：${newName}` }
      );
    });

    // Stash view actions
    $("#btn-create-stash").addEventListener("click", async () => {
      const msg = $("#stash-message-input").value.trim();
      const incUntracked = $("#chk-stash-untracked").checked;
      const res = await runAction(
        "儲存目前修改到 Stash",
        () => api().stash_push(state.currentRepo, msg, incUntracked),
        { successMsg: "已將目前修改儲存到暫存清單！" }
      );
      if (res?.ok) $("#stash-message-input").value = "";
    });

    // Tags view actions
    $("#btn-open-new-tag").addEventListener("click", () => openTagDialog("HEAD"));
    $("#btn-confirm-tag").addEventListener("click", async () => {
      const name = $("#tag-name-input").value.trim();
      const target = $("#tag-target-input").value.trim() || "HEAD";
      const msg = $("#tag-msg-input").value.trim();
      if (!name) return showToast("請輸入標籤名稱（例如 v1.0.0）", "error");
      $("#tag-dialog").close();
      await runAction(`建立標籤 ${name}`, () => api().create_tag(state.currentRepo, name, target, msg), {
        successMsg: `已建立標籤：${name}`,
      });
    });
    $("#btn-push-tags").addEventListener("click", () =>
      runAction("推送所有標籤到團隊 (Push Tags)", () => api().push_tags(state.currentRepo, "origin"), {
        successMsg: "已推送所有標籤至團隊共用資料夾！",
      })
    );

    // Wizard tabs & actions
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
      const res = await runAction("改連共用資料夾", () => api().connect_existing_to_shared(local, shared), { refresh: false });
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
      const res = await runAction(`將分支 ${branch} 推回 Azure`, () => api().sync_to_azure(state.currentRepo, branch, url));
      if (res) {
        $("#azure-output").textContent += `${res.combined_output}\n`;
        if (res.ok) showToast(`已將 ${branch} 同步推回 Azure DevOps！`, "success");
      }
    });

    $("#btn-sync-from-azure").addEventListener("click", async () => {
      const branch = $("#azure-branch-select").value;
      const url = $("#azure-url-input").value.trim();
      const res = await runAction(`從 Azure 拉取分支 ${branch} 並同步給團隊`, () => api().sync_from_azure(state.currentRepo, branch, url));
      if (res) {
        $("#azure-output").textContent += `${res.combined_output}\n`;
        if (res.ok) showToast(`已從 Azure 拉取 ${branch} 並同步給團隊！`, "success");
      }
    });

    // Merge dialog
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
        () => api().merge_into_target(state.currentRepo, src, dst, $("#merge-pull-first").checked, $("#merge-push-after").checked),
        { successMsg: `已成功將 ${src} 合併至 ${dst}！` }
      );
      if (res && !res.ok && state.snapshot?.status?.is_merging) switchView("changes");
    });

    // New branch dialog
    const submitNewBranch = async () => {
      const name = $("#new-branch-name").value.trim();
      const base = $("#new-branch-base").value.trim();
      if (!name) return showToast("請輸入新分支名稱。", "error");
      $("#new-branch-dialog").close();
      await runAction(`建立並 Checkout 分支 ${name}`, () => api().create_branch(state.currentRepo, name, base, true), {
        successMsg: `已建立並 Checkout 至新分支：${name}`,
      });
    };
    $("#btn-confirm-new-branch").addEventListener("click", submitNewBranch);
    $("#new-branch-name").addEventListener("keydown", (e) => { if (e.key === "Enter") submitNewBranch(); });

    window.addEventListener("keydown", (e) => {
      if (e.key === "F5") {
        e.preventDefault();
        refreshRepo();
      }
    });
  }

  // ------------------------------------------------------------------------
  // Resizable Split Panes (Pointer Capture + Keyboard + localStorage)
  // ------------------------------------------------------------------------
  const LAYOUT_KEY = "teamgit-layout-v22";
  const DEFAULT_LAYOUT = {
    sidebarW: 260,
    changesLeftW: 410,
    stagedRatio: 48,
    historyTopRatio: 56,
    inspectorFilesW: 260,
    branchesTopRatio: 58,
    stashesLeftW: 400,
    consoleH: 165,
  };

  let layoutPrefs = { ...DEFAULT_LAYOUT };

  function loadLayoutPrefs() {
    try {
      const raw = localStorage.getItem(LAYOUT_KEY);
      if (raw) Object.assign(layoutPrefs, JSON.parse(raw));
    } catch {}
    applyLayoutPrefs();
  }

  function saveLayoutPrefs() {
    try {
      localStorage.setItem(LAYOUT_KEY, JSON.stringify(layoutPrefs));
    } catch {}
  }

  function applyLayoutPrefs() {
    const r = document.documentElement.style;
    r.setProperty("--sidebar-w", `${layoutPrefs.sidebarW}px`);
    r.setProperty("--changes-left-w", `${layoutPrefs.changesLeftW}px`);
    r.setProperty("--staged-flex", String(layoutPrefs.stagedRatio));
    r.setProperty("--unstaged-flex", String(100 - layoutPrefs.stagedRatio));
    r.setProperty("--history-top-fr", String(layoutPrefs.historyTopRatio));
    r.setProperty("--history-bot-fr", String(100 - layoutPrefs.historyTopRatio));
    r.setProperty("--inspector-files-w", `${layoutPrefs.inspectorFilesW}px`);
    r.setProperty("--branches-top-fr", String(layoutPrefs.branchesTopRatio));
    r.setProperty("--branches-bot-fr", String(100 - layoutPrefs.branchesTopRatio));
    r.setProperty("--stashes-left-w", `${layoutPrefs.stashesLeftW}px`);
    r.setProperty("--console-h", `${layoutPrefs.consoleH}px`);
  }

  function bindResizer(id, { axis, getValue, setValue, min, max, defaultValue, step = 20, invert = false, isRatio = false, containerSel = "" }) {
    const handle = $(id);
    if (!handle) return;

    const clamp = (v) => Math.max(min, Math.min(max, v));
    let startPos = 0;
    let startVal = 0;
    let containerSize = 1;

    handle.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      startPos = axis === "x" ? e.clientX : e.clientY;
      startVal = getValue();
      if (isRatio && containerSel) {
        const rect = $(containerSel).getBoundingClientRect();
        containerSize = Math.max(100, axis === "x" ? rect.width : rect.height);
      }
      handle.setPointerCapture(e.pointerId);
      handle.classList.add("dragging");
      document.body.classList.add("is-resizing");
    });

    handle.addEventListener("pointermove", (e) => {
      if (!handle.hasPointerCapture(e.pointerId)) return;
      const curPos = axis === "x" ? e.clientX : e.clientY;
      const rawDelta = (curPos - startPos) * (invert ? -1 : 1);
      const next = isRatio ? startVal + (rawDelta / containerSize) * 100 : startVal + rawDelta;
      setValue(Math.round(clamp(next)));
      applyLayoutPrefs();
    });

    handle.addEventListener("lostpointercapture", () => {
      handle.classList.remove("dragging");
      document.body.classList.remove("is-resizing");
      saveLayoutPrefs();
    });

    handle.addEventListener("dblclick", () => {
      setValue(defaultValue);
      applyLayoutPrefs();
      saveLayoutPrefs();
    });

    handle.addEventListener("keydown", (e) => {
      const decKey = axis === "x" ? "ArrowLeft" : "ArrowUp";
      const incKey = axis === "x" ? "ArrowRight" : "ArrowDown";
      if (e.key !== decKey && e.key !== incKey) return;
      e.preventDefault();
      const dir = (e.key === incKey ? 1 : -1) * (invert ? -1 : 1);
      const delta = isRatio ? dir * 4 : dir * step;
      setValue(Math.round(clamp(getValue() + delta)));
      applyLayoutPrefs();
      saveLayoutPrefs();
    });
  }

  function setupAllResizers() {
    loadLayoutPrefs();
    bindResizer("#resizer-sidebar", {
      axis: "x",
      getValue: () => layoutPrefs.sidebarW,
      setValue: (v) => { layoutPrefs.sidebarW = v; },
      min: 210,
      max: 390,
      defaultValue: DEFAULT_LAYOUT.sidebarW,
    });
    bindResizer("#resizer-changes-v", {
      axis: "x",
      getValue: () => layoutPrefs.changesLeftW,
      setValue: (v) => { layoutPrefs.changesLeftW = v; },
      min: 280,
      max: 680,
      defaultValue: DEFAULT_LAYOUT.changesLeftW,
    });
    bindResizer("#resizer-zones-h", {
      axis: "y",
      isRatio: true,
      containerSel: ".changes-zones",
      getValue: () => layoutPrefs.stagedRatio,
      setValue: (v) => { layoutPrefs.stagedRatio = v; },
      min: 20,
      max: 80,
      defaultValue: DEFAULT_LAYOUT.stagedRatio,
    });
    bindResizer("#resizer-history-h", {
      axis: "y",
      isRatio: true,
      containerSel: "#history-grid",
      getValue: () => layoutPrefs.historyTopRatio,
      setValue: (v) => { layoutPrefs.historyTopRatio = v; },
      min: 25,
      max: 80,
      defaultValue: DEFAULT_LAYOUT.historyTopRatio,
    });
    bindResizer("#resizer-inspector-v", {
      axis: "x",
      getValue: () => layoutPrefs.inspectorFilesW,
      setValue: (v) => { layoutPrefs.inspectorFilesW = v; },
      min: 160,
      max: 480,
      defaultValue: DEFAULT_LAYOUT.inspectorFilesW,
    });
    bindResizer("#resizer-branches-h", {
      axis: "y",
      isRatio: true,
      containerSel: "#branches-grid",
      getValue: () => layoutPrefs.branchesTopRatio,
      setValue: (v) => { layoutPrefs.branchesTopRatio = v; },
      min: 25,
      max: 82,
      defaultValue: DEFAULT_LAYOUT.branchesTopRatio,
    });
    bindResizer("#resizer-stashes-v", {
      axis: "x",
      getValue: () => layoutPrefs.stashesLeftW,
      setValue: (v) => { layoutPrefs.stashesLeftW = v; },
      min: 260,
      max: 640,
      defaultValue: DEFAULT_LAYOUT.stashesLeftW,
    });
    bindResizer("#resizer-console-h", {
      axis: "y",
      invert: true,
      getValue: () => layoutPrefs.consoleH,
      setValue: (v) => { layoutPrefs.consoleH = v; },
      min: 90,
      max: 420,
      defaultValue: DEFAULT_LAYOUT.consoleH,
    });
  }

  // ------------------------------------------------------------------------
  // Staged <-> Unstaged File Drop Zones & External OS Folder Drop
  // ------------------------------------------------------------------------
  function setupFileDropZones() {
    for (const card of [$("#staged-card"), $("#unstaged-card")]) {
      if (!card) continue;
      const targetZone = card.dataset.dropZone;
      card.addEventListener("dragover", (e) => {
        if (!e.dataTransfer.types.includes("application/x-teamgit-file")) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
        card.classList.add("drop-active");
      });
      card.addEventListener("dragleave", (e) => {
        if (!card.contains(e.relatedTarget)) card.classList.remove("drop-active");
      });
      card.addEventListener("drop", async (e) => {
        card.classList.remove("drop-active");
        const raw = e.dataTransfer.getData("application/x-teamgit-file");
        if (!raw) return;
        e.preventDefault();
        try {
          const file = JSON.parse(raw);
          if (file.scope === targetZone) return;
          if (targetZone === "staged") {
            await runAction(`拖曳暫存 ${file.name}`, () => api().stage_file(state.currentRepo, file.path));
          } else if (targetZone === "unstaged") {
            await runAction(`拖曳取消暫存 ${file.name}`, () => api().unstage_file(state.currentRepo, file.path));
          }
        } catch {}
      });
    }
  }

  function setupExternalFolderDrop() {
    const overlay = $("#external-drop-overlay");
    let dragDepth = 0;

    const isExternalFilesDrag = (e) => {
      const types = Array.from(e.dataTransfer?.types || []);
      return (
        types.includes("Files") &&
        !types.includes("application/x-teamgit-file") &&
        !types.includes("application/x-teamgit-branch")
      );
    };

    window.addEventListener("dragenter", (e) => {
      if (!isExternalFilesDrag(e)) return;
      e.preventDefault();
      dragDepth++;
      overlay.hidden = false;
    });
    window.addEventListener("dragover", (e) => {
      if (!isExternalFilesDrag(e)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    });
    window.addEventListener("dragleave", (e) => {
      if (!isExternalFilesDrag(e)) return;
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) overlay.hidden = true;
    });
    window.addEventListener("drop", (e) => {
      dragDepth = 0;
      overlay.hidden = true;
      if (isExternalFilesDrag(e)) e.preventDefault();
    });

    // Invoked from main.py PyWebView DOMEventHandler with resolved full Windows path
    window.__teamgitHandleDroppedFolder = async (folderPath) => {
      dragDepth = 0;
      overlay.hidden = true;
      if (!folderPath) return;
      showToast(`正在開啟拖曳的專案：${folderPath}`, "info");
      await openRepoPath(folderPath);
    };
  }

  // ------------------------------------------------------------------------
  // Bootstrap
  // ------------------------------------------------------------------------
  async function init() {
    setupDialogFallbacks();
    setupAllResizers();
    setupFileDropZones();
    setupExternalFolderDrop();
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
    window.addEventListener("DOMContentLoaded", () => {
      window.setTimeout(() => {
        if (!window.pywebview?.api && !state.snapshot) init();
      }, 300);
    });
  }
})();
