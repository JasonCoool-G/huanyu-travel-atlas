# 寰宇行迹（huanyu-travel-atlas）多端旅行攻略 Skill

本仓库将 `wuhan-global-atlas` v2 中的 **228 条武汉出发 15 日模块化全球旅行线路**（覆盖 205 个国家/地区）打包为开箱即用的跨客户端 Skill，同时支持：

- **Antigravity 客户端**（全局自动发现）
- **Gemini CLI**（全局自动发现）
- **Gemini 网页版 / 手机 App Gem**（通过 `gemini-gem-pack/` 一键上传 7 个精炼知识文件）

---

## 目录结构

```text
<repo-root>/
├── README.md                                  # 本使用指南
├── .gitignore
├── gemini-gem-pack/                           # Gemini Web/App Gem 知识包（7 个 Markdown + 系统指令）
│   ├── GEM_INSTRUCTIONS.md
│   ├── 00-总目录与228条线路速查表.md
│   ├── 01-亚洲线路精选-69条.md
│   ├── 02-欧洲线路精选-46条.md
│   ├── 03-非洲线路精选-55条.md
│   ├── 04-美洲线路精选-40条.md
│   ├── 05-大洋洲与南极线路精选-18条.md
│   └── 06-个性化优化模板与用户偏好档案.md
└── skills/huanyu-travel-atlas/                # 规范 Skill 源目录
    ├── SKILL.md                               # Skill 触发说明与工作流
    ├── references/
    │   ├── route-catalog-summary.md           # 228 条线路统计与 Top 推荐速查
    │   └── schema-and-fields.md               # 数据字段、偏好档案与补丁格式说明
    ├── scripts/
    │   ├── atlas_cli.py                       # 零依赖 Python 3 CLI（检索/详查/预算/对比/定制/校验/导出）
    │   └── export_gemini_gem.py               # 重新导出 gemini-gem-pack/
    └── data/
        ├── world-countries.json               # 206 个国家/地区元信息与关联索引
        ├── user_profile.json                  # 长期用户旅行偏好档案
        ├── plans/                             # 228 条原版攻略 JSON + index.json
        └── customized/                        # 非破坏式个性化定制版攻略 + custom_index.json
```

---

## 安装到本机 Antigravity / Gemini CLI

克隆本仓库后，建议通过目录联接（Windows Junction）或软链接（macOS/Linux symlink）挂载到各客户端全局目录，零重复占用磁盘且修改即时互通：

- Antigravity：`~/.gemini/config/skills/huanyu-travel-atlas`（Windows：`%USERPROFILE%\.gemini\config\skills\huanyu-travel-atlas`）
- Gemini CLI：`~/.gemini/skills/huanyu-travel-atlas`（Windows：`%USERPROFILE%\.gemini\skills\huanyu-travel-atlas`）
- Open Agent Skills 标准：`~/.agents/skills/huanyu-travel-atlas`（Windows：`%USERPROFILE%\.agents\skills\huanyu-travel-atlas`）

**Windows (PowerShell)：**

```powershell
$target = "<repo-root>\skills\huanyu-travel-atlas"
$links = @(
  "$env:USERPROFILE\.gemini\config\skills\huanyu-travel-atlas",
  "$env:USERPROFILE\.gemini\skills\huanyu-travel-atlas",
  "$env:USERPROFILE\.agents\skills\huanyu-travel-atlas"
)
foreach ($link in $links) {
  New-Item -ItemType Directory -Path (Split-Path -Parent $link) -Force | Out-Null
  New-Item -ItemType Junction -Path $link -Target $target | Out-Null
}
```

**macOS / Linux：**

```bash
TARGET="<repo-root>/skills/huanyu-travel-atlas"
for dir in "$HOME/.gemini/config/skills" "$HOME/.gemini/skills" "$HOME/.agents/skills"; do
  mkdir -p "$dir"
  ln -s "$TARGET" "$dir/huanyu-travel-atlas"
done
```

---

## 快速上手：三种使用方式

### 1. 在 Antigravity / Gemini CLI 中直接对话

打开任意对话直接提问即可自动激活 `huanyu-travel-atlas`：

- **选线与筛选**：
  - 「帮我在寰宇行迹里找 7 日预算 1.5 万以内、适合 10 月份去的欧洲线路，按性价比排前 5。」
  - 「对比一下川藏 G318 和云南/北海道线，帮我看看哪条更适合两个人自驾？」
- **细节问答**：
  - 「给我看 `cn-sichuan-tibet-g318` 第 1 天的详细安排、上车点和 2 人点菜方案。」
  - 「如果 4 个人 10 月去 `cn-sichuan-tibet-g318` 玩 10 天并自驾，重新帮我算下人均和总预算。」
- **个性化优化（自动沉淀偏好 + 非破坏式保存定制版）**：
  - 「我以后旅行偏好慢节奏、不吃辣、不想住青旅、住宿预算放宽到 450 元/晚，帮我记住。」
  - 「把 `cn-sichuan-tibet-g318` 改成 10 天轻松版，每天 09:30 后再出发，保存成我的定制攻略并给我看前后差异。」
  - 「导出我的定制攻略为 Markdown 和 10 天 KML（导入 Google My Maps）。」

### 2. 在 Gemini 网页版 / 手机 App 中创建专属 Gem

1. 打开 Gemini → **Gems** → **新建 Gem**。
2. 将 `gemini-gem-pack/GEM_INSTRUCTIONS.md` 的内容粘贴到「指令（Instructions）」。
3. 在「知识库（Knowledge）」中上传以下 **7 个** `.md` 文件：
   - `00-总目录与228条线路速查表.md`
   - `01-亚洲线路精选-69条.md`
   - `02-欧洲线路精选-46条.md`
   - `03-非洲线路精选-55条.md`
   - `04-美洲线路精选-40条.md`
   - `05-大洋洲与南极线路精选-18条.md`
   - `06-个性化优化模板与用户偏好档案.md`
4. 保存即可随时在手机端/网页端问答、重算预算与调整攻略。
5. 当你在网页/App 里聊出满意修改后，复制 Gem 返回的 JSON 反馈块回到 Antigravity / Gemini CLI，说「帮我同步保存到 `huanyu-travel-atlas`」，再重新运行下方命令更新 Gem 的 `06` 文件即可完成双向闭环：
   ```bash
   python3 skills/huanyu-travel-atlas/scripts/export_gemini_gem.py
   ```
   （Windows 上使用 `py skills\huanyu-travel-atlas\scripts\export_gemini_gem.py`）

### 3. 直接命令行使用 `atlas_cli.py`

> 以下示例以仓库根目录为当前目录（Windows 将 `python3` 换为 `py`）。

```bash
# 搜索线路
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py search --query "日本"

# 查看单日详情（含公交上车点与 2 人点菜）
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py show cn-sichuan-tibet-g318 --section day --day 1 --people 2

# 动态预算重算
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py budget cn-sichuan-tibet-g318 --days 10 --people 4 --month 10 --include-selfdrive

# 查看与管理偏好 / 定制攻略
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py profile show
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py customize list

# 导出 Markdown / KML
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py export-kml cn-sichuan-tibet-g318 --days 7 --out "cn-g318-7d.kml"

# 校验全部 228 条原版 + 所有定制版
python3 skills/huanyu-travel-atlas/scripts/atlas_cli.py validate --all
```
