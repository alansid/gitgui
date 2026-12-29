# TeamGit Design System (`shadcn-ui` + `apple-hig` + `WCAG AA`)

本專案 UI 依據 `design-references` 規範進行審查與實作，結合 **Shadcn/ui**、**Apple Human Interface Guidelines** 與 **Material Design 3 對比標準**：

## 1. 語意化設計 Token（支援深色 / 淺色一鍵切換）
- **Shadcn/ui Zinc 中性色階**：
  - 深色模式：`#09090b` 畫布 / `#111114` 側邊欄與標頭 / `#141418` 卡片 / `#27272a` 細邊框
  - 淺色模式：`#f8f9fb` 畫布 / `#ffffff` 卡片與側邊欄 / `#f4f4f5` 輔助表面 / `#e4e4e7` 細邊框
- **Apple HIG 語意功能色**：
  - Primary：`#0A84FF`（深色）/ `#007AFF`（淺色）
  - Success：`#16A34A` / Destructive：`#DC2626` / Azure：`#0284C7`
- **WCAG AA ≥ 4.5:1 對比度**：
  - 所有次要文字（`#a1a1aa` on `#141418` ≈ 7.6:1、`#52525b` on `#ffffff` ≈ 7.2:1）均超過 4.5:1 基準。

## 2. 排版與 4px 基準網格
- 基準間距：`4 / 8 / 12 / 16 / 20 / 24px`
- 字級階層：`14px` 正文、`12px` 輔助標註、`18px` 頁首標題、`24px` 歡迎主標
- 圓角規範：按鈕與輸入框 `8px`（`--radius`）、卡片 `12px`、狀態標籤 `6px`

## 3. 按鈕視覺階層（Apple HIG Deference + Shadcn Variants）
- 每個主要區塊僅保留 **1 個主視覺 CTA**（實心 Primary / Success），其餘輔助按鈕採 **Outline / Secondary / Ghost**，避免視覺競爭；高風險操作（還原、刪除、取消合併）採柔和紅底 Destructive，懸停時轉為實心紅。
