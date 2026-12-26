---
name: huanyu-travel-atlas
description: >-
  Query, compare, budget-calculate, export (Markdown/KML), and iteratively personalize
  all 228 Wuhan-origin 15-day global travel plans from the user's 寰宇行迹 (wuhan-global-atlas v2)
  collection. Activate whenever the user asks about 寰宇行迹, 228条旅行线路, existing travel guides,
  itinerary details, visas/SIM/self-drive/hotels/restaurants/transit boarding spots, dynamic budget
  recalculation, or wants to optimize/customize a travel guide based on personal feedback.
---

# 寰宇行迹（Huanyu Travel Atlas）攻略问答与个性化优化

本技能内置用户从 Google Drive `wuhan-global-atlas` v2 同步的全部 **228 条武汉出发 15 日模块化全球旅行攻略**（覆盖 205 个国家/地区），以及非破坏式的个性化定制与长期偏好档案。

## 黄金准则

- **严禁直接 `read_file` 原始 400KB 攻略 JSON**（`data/plans/*.json`）。始终通过本技能自带的零依赖 Python CLI 读取切片：
  - `py "<本技能目录>/scripts/atlas_cli.py" ...`
  - 本技能目录在任意客户端中通常位于：
    - Antigravity：`~/.gemini/config/skills/huanyu-travel-atlas`（Windows：`%USERPROFILE%\.gemini\config\skills\huanyu-travel-atlas`）
    - Gemini CLI：`~/.gemini/skills/huanyu-travel-atlas`（Windows：`%USERPROFILE%\.gemini\skills\huanyu-travel-atlas`）
    - 规范源目录：`<repo>/skills/huanyu-travel-atlas`
- **保护原版数据**：个性化修改默认保存到 `data/customized/<base>__<variant>.json`，未经用户明确要求绝不覆盖 `data/plans/*.json`。
- **不编造事实**：坐标、票价、网址、签证细则严格以 CLI 输出为准；涉及实时波动项（机票现价、最新签证变动）主动提醒复核。
- **不擅自写云盘**：除非用户明确要求同步上传至 Google Drive，否则严禁执行 `gdrive mutate`。

## 工作流一：检索与选线（Q&A 入口）

1. 先查看用户长期偏好（决定推荐倾向与后续预算口径）：
   ```powershell
   py "<skill_dir>/scripts/atlas_cli.py" profile show
   ```
2. 按关键词、大洲、预算、自驾、季节、评分检索或对比：
   ```powershell
   py "<skill_dir>/scripts/atlas_cli.py" search --query "川藏"
   py "<skill_dir>/scripts/atlas_cli.py" search --continent Europe --max-7d 15000 --sort value --limit 10
   py "<skill_dir>/scripts/atlas_cli.py" compare <slug1> <slug2> --month 10
   ```
   若用户只想知道整体覆盖概览，可读取 [`references/route-catalog-summary.md`](./references/route-catalog-summary.md)。

## 工作流二：深度问答与动态预算

按需调用 `show --section`，不要一次性拉取全量内容：

- `summary`（默认总览 + 每日目录 + 预算口径 + 定制历史）
- `overview` / `departure` / `selfdrive` / `restrictions` / `sim` / `seasons` / `cost` / `custom-meta`
- `stays`（可加 `--zone <id> --month <1..12> --verbose`）
- `day --day <N> --people <1..4>`（该天逐小时安排、公交上车点、前 3 家餐馆推荐）
- `days --days 1-7`（或加 `--verbose`）
- `meals --day <N> --meal breakfast|lunch|dinner --people <1..4>`（完整 1~4 人点菜方案与评价）
- `transit --days 1-7`（汇总所有公共交通换乘与精确上车点指引）

动态重算预算（支持人数拼房、月份四平台房价趋势、自定义房价、餐饮系数与自驾分摊）：

```powershell
py "<skill_dir>/scripts/atlas_cli.py" budget <slug> --days 10 --people 4 --month 10 --include-selfdrive
```

## 工作流三：反馈驱动的个性化优化闭环

当用户提出修改意见（如“太赶了”“改 9 天”“不想住青旅”“预算提到 450/晚”“不吃辣”“带父母出行”“想加某个景点或换餐厅”）时：

1. **沉淀长期偏好**：若反馈属于长期习惯（饮食忌口、节奏、人数、住宿上限、出发地等），先调用 `profile set` 持久化到 `data/user_profile.json`。
2. **输出调整建议**：对照原方案说明冲突点与逐天修改方案（`保留 / 调整 / 替换 / 删除`）及预算变化；若涉及重大删减先向用户确认，否则直接落地为新的定制变体。
3. **非破坏式持久化**：
   - 将补丁写入临时 UTF-8 JSON 文件（推荐放在当前临时目录，避开 PowerShell 5.1 中文引号转义问题；格式见 [`references/schema-and-fields.md`](./references/schema-and-fields.md)）。
   - 执行 `customize create` / `customize patch`：
     ```powershell
     py "<skill_dir>/scripts/atlas_cli.py" customize patch <slug> --variant relaxed-10d --patch-file <patch.json> --feedback "<用户反馈原文>" --summary "<变更摘要>"
     ```
   - 工具会自动备份、执行宽松结构校验、写入 `_customization.feedbackHistory` 与 `changeLog`，并刷新 `data/customized/custom_index.json`。
4. **验证并展示差异**：
   ```powershell
   py "<skill_dir>/scripts/atlas_cli.py" customize diff <base>__<variant>
   py "<skill_dir>/scripts/atlas_cli.py" budget <base>__<variant> --days <N> --people <P>
   ```
5. **按需导出与同步 Gemini 网页/App Gem**：
   ```powershell
   py "<skill_dir>/scripts/atlas_cli.py" export-md <slug> --days <N> --people <P> --out "<path>.md"
   py "<skill_dir>/scripts/atlas_cli.py" export-kml <slug> --days <N> --out "<path>.kml"
   py "<skill_dir>/scripts/export_gemini_gem.py"
   ```

## 参考文档

- [`references/route-catalog-summary.md`](./references/route-catalog-summary.md) — 228 条线路按大洲/合集/Top20/最低预算/中国自驾环线速查
- [`references/schema-and-fields.md`](./references/schema-and-fields.md) — `TravelPlan` 字段约束、`user_profile.json`、`_customization` 与补丁格式说明
