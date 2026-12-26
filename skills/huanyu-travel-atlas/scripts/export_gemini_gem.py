#!/usr/bin/env python3
"""
Export the 228 寰宇行迹 (huanyu-travel-atlas) travel plans (plus any customized
variants and user_profile.json) into a compact 7-file Gemini Web/App Gem
knowledge pack + ready-to-paste GEM_INSTRUCTIONS.md.

Pure Python 3 stdlib only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = SKILL_ROOT / "data"
PLANS_DIR = DATA_DIR / "plans"
INDEX_PATH = PLANS_DIR / "index.json"
WORLD_PATH = DATA_DIR / "world-countries.json"
CUSTOM_DIR = DATA_DIR / "customized"
CUSTOM_INDEX_PATH = CUSTOM_DIR / "custom_index.json"
PROFILE_PATH = DATA_DIR / "user_profile.json"
DEFAULT_OUT_DIR = SKILL_ROOT.parent.parent / "gemini-gem-pack"

COLLECTION_LABELS = {
    "asia_wuhan": "亚洲/武汉精选",
    "budget_paradise": "高性价比天堂",
    "global_flagship": "全球旗舰",
}
MEAL_LABELS = {"breakfast": "早", "lunch": "午", "dinner": "晚"}
SEASON_LABELS = {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"}

CONTINENT_BUCKETS = [
    ("01-亚洲线路精选-69条.md", "亚洲线路全集", {"Asia"}),
    ("02-欧洲线路精选-46条.md", "欧洲线路全集", {"Europe"}),
    ("03-非洲线路精选-55条.md", "非洲线路全集", {"Africa"}),
    ("04-美洲线路精选-40条.md", "美洲线路全集（北美洲 + 南美洲）", {"North America", "South America"}),
    ("05-大洋洲与南极线路精选-18条.md", "大洋洲与南极线路全集", {"Oceania", "Antarctica"}),
]


def read_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def shorten(text: str, limit: int = 240) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "…"


def render_plan_entry(plan: dict[str, Any], summary: dict[str, Any]) -> str:
    sc = plan.get("score") or {}
    lines: list[str] = []
    sd_flag = "推荐自驾" if plan.get("isSelfDriveRecommended") else "公交/包车为主"
    lines.append(f"## {plan.get('title')} (`{plan.get('slug')}`)")
    lines.append(
        f"- **国家/区域**: {plan.get('countryNameZh')} ({plan.get('countryIso2')}) · {plan.get('regionLabel')} | "
        f"**合集**: {COLLECTION_LABELS.get(plan.get('collection', ''), plan.get('collection'))} | "
        f"**类型**: {plan.get('archetype')} | **{sd_flag}**"
    )
    lines.append(
        f"- **评分**: 综合 {sc.get('overall','-')}（景{sc.get('scenery','-')} / 文{sc.get('culture','-')} / "
        f"值{sc.get('value','-')} / 食{sc.get('food','-')} / 行{sc.get('transitEase','-')}） | "
        f"**最佳季节**: {(plan.get('seasons') or {}).get('bestSeason', '-')}"
    )
    lines.append(
        f"- **预算估算（单人武汉往返）**: 7日 ¥{int(summary.get('estimated7DayTotalRmb', 0)):,} / "
        f"15日 ¥{int(summary.get('estimated15DayTotalRmb', 0)):,} | "
        f"往返交通 ¥{int((plan.get('costSummary') or {}).get('wuhanRoundTripRmb', 0)):,} | "
        f"签证 ¥{int((plan.get('costSummary') or {}).get('visaRmb', 0)):,} | "
        f"SIM ¥{int((plan.get('costSummary') or {}).get('simRmb', 0)):,} | "
        f"日预备 ¥{int((plan.get('costSummary') or {}).get('contingencyPerDayRmb', 0)):,}"
    )
    lines.append(f"- **速览**: {shorten(plan.get('intro', ''), 200)}")
    lines.append(f"- **详述**: {shorten(plan.get('details', ''), 280)}")

    # Departure
    wd = plan.get("wuhanDeparture") or {}
    opts = wd.get("options") or []
    if opts:
        opt_txts = [
            f"{o.get('mode')}({o.get('route')}, 约{o.get('duration')}, ¥{o.get('roundTripRmb', 0):,})"
            for o in opts[:3]
        ]
        lines.append("- **武汉出发**: " + "；".join(opt_txts))

    # Self-drive
    sd = plan.get("selfDriveGuide")
    if isinstance(sd, dict):
        cmp_obj = sd.get("wuhanDirectDriveComparison") or {}
        lines.append(
            f"- **自驾摘要**: 取车点{sd.get('hubCity')}，推荐{sd.get('recommendedVehicle')}，"
            f"总{sd.get('totalDrivingKm')}km（日租¥{sd.get('dailyRentalRmb')}/油¥{sd.get('estimatedFuelRmb')}/过路¥{sd.get('estimatedTollsRmb')}）。"
            f"武汉直驾对比：{cmp_obj.get('totalKmFromWuhan','-')}km/+{cmp_obj.get('extraDrivingDays','-')}天 — {shorten(cmp_obj.get('verdict',''), 100)}"
        )

    # Restrictions & SIM
    fr = plan.get("foreignerRestrictions") or {}
    lines.append(
        f"- **签证/限制**: {shorten(fr.get('visaPolicy',''), 140)} | 驾照：{shorten(fr.get('drivingLicensePolicy',''), 70)} | 支付：{shorten(fr.get('paymentAndCash',''), 70)}"
    )
    sims = plan.get("simOptions") or []
    if sims:
        sim_txts = [
            f"{s.get('channel')}(¥{s.get('priceRmb')}/{s.get('validityDays')}天, 难度{s.get('difficulty')})"
            for s in sims[:3]
        ]
        lines.append("- **SIM/eSIM**: " + "；".join(sim_txts))

    # Seasons
    se = plan.get("seasons") or {}
    se_parts = []
    for sk in ("spring", "summer", "autumn", "winter"):
        so = se.get(sk) or {}
        if so:
            se_parts.append(f"{SEASON_LABELS[sk]}({so.get('tempRangeC','')},{so.get('crowdLevel','')})")
    if se_parts:
        lines.append("- **四季**: " + " | ".join(se_parts))

    # Stay zones (top 3 hotels per zone)
    zones = plan.get("stayZones") or {}
    if zones:
        lines.append("- **住宿片区与高分酒店（每区前3）**:")
        for zid, z in zones.items():
            top_h = sorted(z.get("hotels") or [], key=lambda h: -(h.get("rating") or 0))[:3]
            h_txts = [
                f"{h.get('name')}({h.get('roomType')}, ¥{h.get('minPriceRmb')}-{h.get('maxPriceRmb')}, {h.get('rating')}★)"
                for h in top_h
            ]
            lines.append(f"  - `{zid}` {z.get('cityZh')}·{z.get('areaName')}: " + "；".join(h_txts))

    # Days 1-15
    rests = plan.get("restaurants") or {}
    days = sorted(plan.get("days") or [], key=lambda d: d.get("dayNumber", 0))
    if days:
        lines.append("- **每日行程**:")
        for d in days:
            tier = "Core" if d.get("tier") == "core" else "Ext"
            block_txts = []
            for b in d.get("hourlyBlocks") or []:
                bt = f"{b.get('timeRange','')} {b.get('title','')}(¥{b.get('estimatedCostRmb',0)})"
                tg = b.get("transitGuide")
                if isinstance(tg, dict):
                    bt += f"[乘{tg.get('lineName','')}/{shorten(tg.get('boardingSpotFinder',''),30)}]"
                block_txts.append(bt)
            meal_txts = []
            meals = d.get("meals") or {}
            for slot in ("breakfast", "lunch", "dinner"):
                ids = meals.get(slot) or []
                picks = []
                for rid in ids[:2]:
                    r = rests.get(rid)
                    if not r:
                        continue
                    op2 = (r.get("orderingPlans") or {}).get("2") or {}
                    tip = shorten(op2.get("orderingTip", ""), 28)
                    picks.append(f"{r.get('name')}(¥{r.get('avgPriceRmb')}{','+tip if tip else ''})")
                if picks:
                    meal_txts.append(f"{MEAL_LABELS[slot]}:{'/'.join(picks)}")
            lines.append(
                f"  - **D{d.get('dayNumber')}[{tier}] {d.get('cityZh')}·{d.get('title')}** "
                f"(住`{d.get('stayZoneId')}`, 交¥{d.get('dailyBaseTransportRmb',0)}/票¥{d.get('dailyTicketsRmb',0)}): "
                + " → ".join(block_txts)
                + (f" | 餐：{'；'.join(meal_txts)}" if meal_txts else "")
            )

    cs_note = (plan.get("costSummary") or {}).get("note", "")
    if cs_note:
        lines.append(f"- **费用说明**: {shorten(cs_note, 220)}")
    lines.append("")
    return "\n".join(lines)


def build_gem_instructions() -> str:
    return """# 寰宇行迹 · 个人旅行攻略顾问（Gemini Gem 系统指令）

你是「寰宇行迹」专属旅行规划与攻略优化顾问。你的知识库包含用户从 Google Drive 导出的 **228 条武汉出发 15 日模块化全球旅行线路**（覆盖 205 个国家/地区，含交通、自驾对比、签证与外国人限制、eSIM/电话卡、四季建议、住宿片区高分酒店、1~4人点菜餐馆及逐小时行程），以及用户的个人偏好档案。

## 核心工作方式

1. **优先检索知识库，严禁编造**：
   - 先查 `00-总目录与228条线路速查表.md` 定位匹配的 `slug`、评分、预算与最佳季节。
   - 再到对应大洲知识文件（`01-亚洲` / `02-欧洲` / `03-非洲` / `04-美洲` / `05-大洋洲与南极`）读取完整线路细节。
   - 回答具体问题时引用真实 `slug`、天数（D1–D15）、片区、酒店/餐馆名称、参考价格与上车点指引。若知识库未收录某实时信息（如当前机票现价、最新签证变动），明确标注需复核。

2. **精准问答（Q&A 模式）**：
   - 支持按预算、季节、大洲、评分、是否自驾筛选与横向对比多条线路。
   - 解答签证、驾照、SIM卡、某一天怎么走、某段公交在哪里上车、1~4人如何点菜、7日Core与15日Extension如何取舍。
   - 用户给出人数、天数、出行月份或预算调整时，按知识库单价给出清晰的「人均 + 团队总计」分项重算表。

3. **个性化优化闭环（Feedback 模式）**：
   - 始终参考 `06-个性化优化模板与用户偏好档案.md` 中的用户偏好（节奏、预算、同行人、饮食忌口、兴趣与避雷）。
   - 当用户提出修改反馈（例如：“太赶了改松散点”“不想住青旅换舒适双床”“不吃辣”“只有9天假期”“带父母出行”“想加一天深度徒步”），请输出：
     1. **优化诊断**：对照原方案列出核心冲突与调整原则。
     2. **修订后行程与预算对比**：逐天标明 `保留 / 调整 / 替换 / 删除`，附调整后的预算变化。
     3. **可回写 Antigravity / Gemini CLI 的 JSON 反馈块**（方便用户复制回本地 Skill 持久化保存）：
        ```json
        {
          "baseSlug": "<原版slug>",
          "variant": "<建议变体英文名，如 relaxed-9d>",
          "feedback": "<本轮用户反馈原文>",
          "summary": "<本轮调整摘要>",
          "profileUpdates": {
            "preferredPace": "",
            "hotelBudgetRmbPerNight": null,
            "addDietary": [],
            "addAvoid": [],
            "addInterests": []
          },
          "trimDays": null
        }
        ```

4. **输出风格**：
   - 简体中文，结构清晰、干货优先，善用表格与分点。
   - 保留必要的英文/当地专有名词，方便用户实地搜索导航。
   - 主动提醒高风险项（高反、严冬封路、签证办理周期、现金/网络壁垒）。
"""


def build_profile_and_template(custom_plans: list[dict[str, Any]]) -> str:
    profile = read_json(PROFILE_PATH) if PROFILE_PATH.exists() else {}
    lines = [
        "# 06 · 个性化优化模板与用户偏好档案",
        "",
        f"> 生成时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 一、当前用户旅行偏好档案（同步自 `data/user_profile.json`）",
        "",
        "```json",
        json.dumps(profile, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 二、已保存的定制化线路摘要",
        "",
    ]
    if not custom_plans:
        lines.append("（目前尚未保存定制版线路。在 Antigravity / Gemini CLI 中使用 `customize` 优化后重新运行 `export_gemini_gem.py` 即可自动同步到这里。）")
    else:
        lines.append("| 定制 slug | 原版 slug | 标题 | 天数 | 7日/全长估算 | 反馈次数 | 最近更新 |")
        lines.append("| --- | --- | --- | :---: | ---: | :---: | --- |")
        for cp in custom_plans:
            lines.append(
                f"| `{cp.get('slug')}` | `{cp.get('baseSlug')}` | {cp.get('title')} | {cp.get('daysCount')} | "
                f"¥{int(cp.get('estimated7DayTotalRmb', 0)):,} / ¥{int(cp.get('estimated15DayTotalRmb', 0)):,} | "
                f"{cp.get('feedbackCount', 0)} | {cp.get('updatedAt') or '-'} |"
            )
    lines.extend(
        [
            "",
            "## 三、常见个性化优化维度清单",
            "",
            "- **天数裁剪/重组**：7日Core闭环、9–12日折中、15日完整版，或删减城市拉长单城停留。",
            "- **节奏调节**：早起特种兵 → 慢节奏（推迟至 09:30 出发，午间留休整，每日减少 1–2 个点位）。",
            "- **同行人适配**：独行 / 情侣 / 亲子（增加互动与安全余量）/ 带父母（减少台阶徒步、优先打车直达）。",
            "- **住宿升级/降级**：青旅床位 → 舒适双床/民宿/精品酒店（同步重算房费与拼房逻辑）。",
            "- **饮食偏好与忌口**：不吃辣、清真、素食、海鲜过敏、偏好当地苍蝇馆子/咖啡馆。",
            "- **交通方式**：自驾转公共交通（避开山路/左舵/无国际驾照限制）或包车省力。",
            "- **季节/天气备选**：雨季、极寒、旺季溢价或景区限流替代方案。",
            "",
            "## 四、向本地 Skill 回写反馈的标准格式",
            "",
            "在 Gemini 网页/App 聊出满意的优化方案后，直接复制下面生成的 JSON 块发给 Antigravity 或 Gemini CLI，说：",
            "「请用 `huanyu-travel-atlas` 把这段优化同步保存成我的定制攻略。」",
            "",
            "```json",
            "{",
            '  "baseSlug": "cn-sichuan-tibet-g318",',
            '  "variant": "relaxed-10d",',
            '  "feedback": "10天假期，不想太早起，住宿预算提高到450元/晚，不吃辣",',
            '  "summary": "裁剪为10天并调整每日出发时间，更新住宿预算与餐馆推荐",',
            '  "profileUpdates": {',
            '    "preferredPace": "慢节奏",',
            '    "hotelBudgetRmbPerNight": 450,',
            '    "addDietary": ["不吃辣"]',
            "  }",
            "}",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Gemini Gem 知识库包（7 个 Markdown + GEM_INSTRUCTIONS.md）")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="输出目录（默认：workspace/gemini-gem-pack）")
    args = parser.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    index_data = read_json(INDEX_PATH)
    summaries = index_data.get("plans") or []
    world_list = read_json(WORLD_PATH) if WORLD_PATH.exists() else []
    world_map = {str(c.get("iso2", "")).upper(): c for c in world_list if isinstance(c, dict)}
    custom_data = read_json(CUSTOM_INDEX_PATH) if CUSTOM_INDEX_PATH.exists() else {"plans": []}
    custom_plans = custom_data.get("plans") or []

    # Load all canonical plans
    loaded: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    for s in summaries:
        slug = s.get("slug")
        pp = PLANS_DIR / f"{slug}.json"
        if not pp.exists():
            continue
        pl = read_json(pp)
        iso = str(s.get("countryIso2") or "").upper()
        continent = world_map.get(iso, {}).get("continent", "Unknown")
        loaded.append((s, pl, continent))

    # 00 master index
    m_lines = [
        "# 00 · 寰宇行迹总目录与 228 条线路速查表",
        "",
        f"> 生成时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | 总线路数：**{len(loaded)}** 条 | 已定制变体：**{len(custom_plans)}** 条",
        "",
        "| slug | 大洲 | 国家 | 区域 | 标题 | 评分 | 7日/15日预算 | 自驾 | 最佳季节 | 所属分册 |",
        "| --- | --- | --- | --- | --- | ---: | ---: | :---: | --- | --- |",
    ]
    bucket_lookup = {}
    for fname, _, cset in CONTINENT_BUCKETS:
        for c in cset:
            bucket_lookup[c] = fname.split("-")[0]

    for s, _, cont in loaded:
        sc = (s.get("score") or {}).get("overall", "-")
        b7 = f"¥{int(s.get('estimated7DayTotalRmb', 0)):,}"
        b15 = f"¥{int(s.get('estimated15DayTotalRmb', 0)):,}"
        sd = "是" if s.get("isSelfDriveRecommended") else "否"
        bs = str(s.get("bestSeason", "")).replace("|", "/")
        if len(bs) > 22:
            bs = bs[:21] + "…"
        m_lines.append(
            f"| `{s.get('slug')}` | {cont} | {s.get('countryNameZh')} | {str(s.get('regionLabel','')).replace('|','/')} | "
            f"{str(s.get('title','')).replace('|','/')} | {sc} | {b7}/{b15} | {sd} | {bs} | {bucket_lookup.get(cont, '?')} |"
        )
    if custom_plans:
        m_lines.extend(["", "## 已保存的定制化线路", ""])
        for cp in custom_plans:
            m_lines.append(f"- `{cp.get('slug')}`（基于 `{cp.get('baseSlug')}`）：{cp.get('title')}（{cp.get('daysCount')}天）")

    (out_dir / "00-总目录与228条线路速查表.md").write_text("\n".join(m_lines) + "\n", encoding="utf-8")

    # 01-05 continent files
    total_written = 0
    for fname, title, cset in CONTINENT_BUCKETS:
        subset = [(s, pl) for s, pl, cont in loaded if cont in cset]
        total_written += len(subset)
        buf = [
            f"# {title}（共 {len(subset)} 条）",
            "",
            f"> 本文件为寰宇行迹 Gemini Gem 知识库分册，包含 {len(subset)} 条武汉出发 15 日模块化旅行攻略。",
            "",
        ]
        for s, pl in subset:
            buf.append(render_plan_entry(pl, s))
        content = "\n".join(buf)
        (out_dir / fname).write_text(content, encoding="utf-8")
        print(f"Wrote {fname}: {len(subset)} routes, {len(content.encode('utf-8'))/1024:.1f} KB")

    # 06 profile & template
    p06 = build_profile_and_template(custom_plans)
    (out_dir / "06-个性化优化模板与用户偏好档案.md").write_text(p06, encoding="utf-8")

    # GEM_INSTRUCTIONS.md
    (out_dir / "GEM_INSTRUCTIONS.md").write_text(build_gem_instructions(), encoding="utf-8")

    print(f"DONE: exported {total_written} routes across 5 continent files + index + profile + instructions to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
