#!/usr/bin/env python3
"""Deterministic scoring and ranking script for github-project-scout.

Zero external dependencies; compatible with Python 3.9+.
Computes a 0-100 score from explicit semantic fields supplied by the AI agent
plus date-based freshness and star signals, applies avoid-tag penalties and
knockout rules, and writes ranking.json and ranking.md.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def normalize_tags(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, list):
        items = value
    else:
        return []
    result: list[str] = []
    for raw in items:
        text = str(raw or "").strip().lower()
        text = text.replace("_", "-").replace("+", "-")
        text = re.sub(r"[\s/]+", "-", text)
        text = re.sub(r"-+", "-", text).strip("-")
        if text and text not in result:
            result.append(text)
    return result


def parse_commit_date(raw: Any) -> date | None:
    if not raw:
        return None
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def compute_freshness_score(last_commit: Any, stars: Any, today: date) -> tuple[int, str]:
    """Compute 0-15 freshness & community score deterministically."""
    commit_date = parse_commit_date(last_commit)
    if commit_date is None:
        activity_pts = 0
        activity_note = "last_commit missing"
    else:
        days = max((today - commit_date).days, 0)
        if days <= 180:
            activity_pts = 10
            activity_note = f"active ({days}d ago)"
        elif days <= 365:
            activity_pts = 7
            activity_note = f"maintained ({days}d ago)"
        elif days <= 730:
            activity_pts = 3
            activity_note = f"aging ({days}d ago)"
        else:
            activity_pts = 0
            activity_note = f"stale ({days}d ago)"

    star_count = safe_int(stars, 0)
    if star_count >= 500:
        star_pts = 5
    elif star_count >= 100:
        star_pts = 4
    elif star_count >= 20:
        star_pts = 3
    elif star_count > 0:
        star_pts = 1
    else:
        star_pts = 0

    return activity_pts + star_pts, f"{activity_note}, {star_count} stars"


def score_candidate(
    candidate: dict[str, Any],
    *,
    prefer_tags: list[str],
    avoid_tags: list[str],
    today: date,
) -> dict[str, Any]:
    runnable = int(clamp(safe_float(candidate.get("runnable_score"), 10), -10, 25))
    low_bug = int(clamp(safe_float(candidate.get("low_bug_score"), 7), 0, 15))
    freshness, freshness_note = compute_freshness_score(
        candidate.get("last_commit"),
        candidate.get("stars"),
        today,
    )
    resume_value = int(clamp(safe_float(candidate.get("resume_value_score"), 10), 0, 20))
    hardware_fit = int(clamp(safe_float(candidate.get("hardware_fit_score"), 8), 0, 15))
    beginner_fit = int(clamp(safe_float(candidate.get("beginner_fit_score"), 5), 0, 10))

    base_total = runnable + low_bug + freshness + resume_value + hardware_fit + beginner_fit

    repo_tags = normalize_tags(candidate.get("tags"))
    risk_tags = normalize_tags(candidate.get("risk_tags"))

    prefer_hits = [t for t in prefer_tags if t in repo_tags]
    avoid_hits = [t for t in avoid_tags if t in risk_tags or t in repo_tags]

    prefer_bonus = min(6, len(prefer_hits) * 2)
    avoid_penalty = len(avoid_hits) * 8

    final_score = int(clamp(base_total + prefer_bonus - avoid_penalty, 0, 100))

    raw_knockouts = candidate.get("knockout_reasons") or []
    knockout_reasons = [str(x).strip() for x in raw_knockouts if str(x).strip()]
    eliminated = len(knockout_reasons) > 0

    return {
        "name": str(candidate.get("name", "unnamed-repo")),
        "repo_url": str(candidate.get("repo_url", "")),
        "direction": str(candidate.get("direction", "")),
        "license": str(candidate.get("license", "Unknown")),
        "stars": safe_int(candidate.get("stars"), 0),
        "last_commit": str(candidate.get("last_commit", "Unknown")),
        "eliminated": eliminated,
        "knockout_reasons": knockout_reasons,
        "final_score": 0 if eliminated else final_score,
        "raw_total_before_knockout": final_score,
        "breakdown": {
            "runnable": runnable,
            "low_bug": low_bug,
            "freshness": freshness,
            "resume_value": resume_value,
            "hardware_fit": hardware_fit,
            "beginner_fit": beginner_fit,
            "prefer_bonus": prefer_bonus,
            "avoid_penalty": -avoid_penalty,
        },
        "freshness_note": freshness_note,
        "prefer_hits": prefer_hits,
        "avoid_hits": avoid_hits,
        "minimal_run_path": str(candidate.get("minimal_run_path", "")),
        "resume_mod_ideas": [str(x) for x in (candidate.get("resume_mod_ideas") or [])],
        "notes": str(candidate.get("notes", "")),
    }


def assign_verdicts(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(
        scored,
        key=lambda item: (
            0 if not item["eliminated"] else 1,
            -item["final_score"],
            -item["breakdown"]["runnable"],
            -item["breakdown"]["freshness"],
        ),
    )
    active_rank = 0
    for item in ordered:
        if item["eliminated"]:
            item["verdict"] = "淘汰 (Eliminated)"
        else:
            active_rank += 1
            if active_rank == 1:
                item["verdict"] = "主选 (Primary)"
            elif active_rank == 2:
                item["verdict"] = "备选 (Backup)"
            else:
                item["verdict"] = "候补 (Watchlist)"
    return ordered


def render_markdown(
    ranked: list[dict[str, Any]],
    *,
    profile: dict[str, Any],
    today: date,
) -> str:
    lines: list[str] = [
        "# GitHub 候选项目确定性打分报告",
        "",
        f"- 评估日期：`{today.isoformat()}`",
    ]
    if profile.get("user_goal"):
        lines.append(f"- 目标需求：{profile['user_goal']}")
    if profile.get("prefer_tags"):
        lines.append(f"- 偏好标签：`{', '.join(normalize_tags(profile['prefer_tags']))}`")
    if profile.get("avoid_tags"):
        lines.append(f"- 避雷标签：`{', '.join(normalize_tags(profile['avoid_tags']))}`")

    lines.extend(
        [
            "",
            "## 综合排名表（满分 100）",
            "",
            "| 结论 | 项目 | 总分 | 跑通(25) | 低Bug(15) | 时效(15) | 简历(20) | 算力(15) | 新手(10) | 偏好/避雷 | 最近提交 / Stars |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )

    for item in ranked:
        b = item["breakdown"]
        mod_str = f"+{b['prefer_bonus']} / {b['avoid_penalty']}"
        repo_cell = (
            f"[{item['name']}]({item['repo_url']})" if item["repo_url"] else item["name"]
        )
        lines.append(
            f"| {item['verdict']} | {repo_cell} | **{item['final_score']}** "
            f"| {b['runnable']} | {b['low_bug']} | {b['freshness']} "
            f"| {b['resume_value']} | {b['hardware_fit']} | {b['beginner_fit']} "
            f"| {mod_str} | {item['last_commit']} / {item['stars']}⭐ |"
        )

    lines.extend(["", "## 详细说明与风险提示", ""])
    for item in ranked:
        lines.append(f"### {item['verdict']}：{item['name']}（{item['final_score']} 分）")
        if item["repo_url"]:
            lines.append(f"- 仓库地址：{item['repo_url']}")
        lines.append(f"- 活跃度核查：{item['freshness_note']}（License: {item['license']}）")
        if item["minimal_run_path"]:
            lines.append(f"- 最小跑通路径：{item['minimal_run_path']}")
        if item["resume_mod_ideas"]:
            lines.append("- 可写进简历的改造点：")
            for idea in item["resume_mod_ideas"]:
                lines.append(f"  - {idea}")
        if item["avoid_hits"]:
            lines.append(f"- ⚠️ 命中避雷项：`{', '.join(item['avoid_hits'])}`（已扣分）")
        if item["knockout_reasons"]:
            lines.append(f"- ❌ 一票否决原因：{'; '.join(item['knockout_reasons'])}")
        if item["notes"]:
            lines.append(f"- 备注：{item['notes']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministically score and rank GitHub candidate projects."
    )
    parser.add_argument("--candidates", required=True, help="Path to candidates JSON file.")
    parser.add_argument("--profile", default="", help="Optional path to user profile JSON file.")
    parser.add_argument("--out", required=True, help="Output directory for ranking.json and ranking.md.")
    parser.add_argument("--today", default="", help="Optional YYYY-MM-DD override for testing.")
    args = parser.parse_args()

    today = parse_commit_date(args.today) if args.today else date.today()
    if today is None:
        raise ValueError(f"Invalid --today date: {args.today}")

    raw_candidates = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    if isinstance(raw_candidates, dict) and isinstance(raw_candidates.get("candidates"), list):
        candidates = raw_candidates["candidates"]
    elif isinstance(raw_candidates, list):
        candidates = raw_candidates
    else:
        raise ValueError("candidates JSON must be a list or an object containing a 'candidates' list")

    profile: dict[str, Any] = {}
    if args.profile:
        profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))

    prefer_tags = normalize_tags(profile.get("prefer_tags"))
    avoid_tags = normalize_tags(profile.get("avoid_tags"))

    scored = [
        score_candidate(c, prefer_tags=prefer_tags, avoid_tags=avoid_tags, today=today)
        for c in candidates
    ]
    ranked = assign_verdicts(scored)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    payload = {
        "evaluated_at": today.isoformat(),
        "profile": profile,
        "ranked_candidates": ranked,
    }
    (out_dir / "ranking.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "ranking.md").write_text(
        render_markdown(ranked, profile=profile, today=today),
        encoding="utf-8",
    )

    print(f"Wrote {out_dir / 'ranking.json'} and {out_dir / 'ranking.md'} ({len(ranked)} candidates).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
