#!/usr/bin/env python3
"""Zero-dependency repository X-ray script for project-mastery-tutor.

Compatible with Python 3.9+. Scans a local codebase safely (read-only),
skips noisy build/VCS directories, and summarizes:
- Language breakdown (file counts & line counts)
- Compact directory tree
- Dependency / build / container / ROS manifests
- Suspected entry-point scripts
- Key configuration and robot/model asset files
- Runnable-looking command blocks from README
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any


EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
    "out",
    "target",
    ".idea",
    ".vscode",
    "wandb",
    "mlruns",
    "logs",
    ".next",
    ".nuxt",
    "site-packages",
}

MANIFEST_NAMES = {
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "setup.py",
    "setup.cfg",
    "environment.yml",
    "environment.yaml",
    "conda.yml",
    "conda.yaml",
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "makefile",
    "cmakelists.txt",
    "package.json",
    "package.xml",
    "cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "pixi.toml",
}

LANGUAGE_SUFFIXES = {
    ".py": "Python",
    ".ipynb": "Jupyter Notebook",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".cu": "CUDA",
    ".rs": "Rust",
    ".go": "Go",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".json": "JSON",
    ".md": "Markdown",
    ".urdf": "URDF",
    ".xacro": "Xacro",
    ".mjcf": "MJCF",
    ".usd": "USD",
    ".usda": "USD",
}

ENTRY_NAME_HINTS = {
    "main.py",
    "app.py",
    "run.py",
    "train.py",
    "play.py",
    "eval.py",
    "infer.py",
    "demo.py",
    "cli.py",
    "server.py",
    "manage.py",
    "index.js",
    "index.ts",
    "main.cpp",
    "main.c",
    "main.go",
    "main.rs",
}

CONFIG_SUFFIXES = {".yaml", ".yml", ".toml", ".ini", ".cfg", ".urdf", ".xacro", ".mjcf"}


def read_text_safely(path: Path, max_bytes: int = 32768) -> str:
    try:
        data = path.read_bytes()[:max_bytes]
        if b"\x00" in data:
            return ""
        return data.decode("utf-8", errors="ignore")
    except OSError:
        return ""


def count_lines_safely(path: Path, max_bytes: int = 262144) -> int:
    try:
        if path.stat().st_size > max_bytes:
            data = path.read_bytes()[:max_bytes]
            return data.count(b"\n") + 1
        data = path.read_bytes()
        if b"\x00" in data:
            return 0
        return data.count(b"\n") + (1 if data else 0)
    except OSError:
        return 0


def build_tree(root: Path, max_depth: int, max_entries: int) -> list[str]:
    lines: list[str] = [f"{root.name}/"]
    count = 0

    def walk(directory: Path, prefix: str, depth: int) -> None:
        nonlocal count
        if depth > max_depth or count >= max_entries:
            return
        try:
            entries = sorted(
                directory.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return

        filtered = [
            e for e in entries if not (e.is_dir() and e.name.lower() in EXCLUDED_DIRS)
        ]
        for idx, entry in enumerate(filtered):
            if count >= max_entries:
                lines.append(f"{prefix}└── ... (truncated)")
                return
            is_last = idx == len(filtered) - 1
            connector = "└── " if is_last else "├── "
            suffix = "/" if entry.is_dir() else ""
            lines.append(f"{prefix}{connector}{entry.name}{suffix}")
            count += 1
            if entry.is_dir():
                extension = "    " if is_last else "│   "
                walk(entry, prefix + extension, depth + 1)

    walk(root, "", 1)
    return lines


def extract_readme_commands(root: Path) -> tuple[str | None, list[str]]:
    readme_path: Path | None = None
    for candidate in ("README.md", "README.zh.md", "README_zh.md", "readme.md"):
        p = root / candidate
        if p.is_file():
            readme_path = p
            break
    if readme_path is None:
        return None, []

    text = read_text_safely(readme_path, max_bytes=65536)
    shell_langs = {"", "bash", "sh", "shell", "zsh", "powershell", "ps1", "console", "cmd"}
    cmd_hint = re.compile(
        r"\b(git|pip|python|python3|conda|uv|docker|npm|pnpm|yarn|cargo|make|cmake|colcon|ros2|pytest|bash|sh)\b"
    )

    commands: list[str] = []
    in_fence = False
    fence_lang = ""
    buf: list[str] = []

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            if not in_fence:
                in_fence = True
                fence_lang = stripped[3:].strip().lower().split()[0] if stripped[3:].strip() else ""
                buf = []
            else:
                in_fence = False
                if fence_lang in shell_langs:
                    cleaned = "\n".join(buf).strip()
                    if cleaned and cmd_hint.search(cleaned):
                        snippet = "\n".join(cleaned.splitlines()[:10])
                        if snippet not in commands:
                            commands.append(snippet)
                        if len(commands) >= 6:
                            break
                buf = []
        elif in_fence:
            buf.append(raw_line)

    return readme_path.name, commands


def scan_repository(root: Path, max_depth: int, max_tree_entries: int) -> dict[str, Any]:
    lang_files: Counter[str] = Counter()
    lang_lines: Counter[str] = Counter()
    manifests: list[str] = []
    entrypoints: list[str] = []
    configs: list[str] = []
    total_files = 0
    has_learning_journal = (root / ".learning-journal.md").is_file()

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d.lower() not in EXCLUDED_DIRS
        )
        current = Path(dirpath)
        for fname in sorted(filenames):
            fpath = current / fname
            rel = fpath.relative_to(root).as_posix()
            total_files += 1
            lower_name = fname.lower()
            suffix = fpath.suffix.lower()

            if suffix in LANGUAGE_SUFFIXES:
                lang = LANGUAGE_SUFFIXES[suffix]
                lang_files[lang] += 1
                lang_lines[lang] += count_lines_safely(fpath)

            if lower_name in MANIFEST_NAMES or lower_name.startswith("requirements"):
                manifests.append(rel)

            is_entry = lower_name in ENTRY_NAME_HINTS
            if not is_entry and suffix == ".py":
                sample = read_text_safely(fpath, max_bytes=16384)
                if 'if __name__ == "__main__"' in sample or "if __name__ == '__main__'" in sample:
                    is_entry = True
            if is_entry:
                entrypoints.append(rel)

            if (
                not rel.startswith(".github/")
                and "/.github/" not in rel
                and (
                    suffix in CONFIG_SUFFIXES
                    or "cfg" in lower_name
                    or "config" in lower_name
                    or lower_name == ".env.example"
                )
            ):
                if rel not in manifests:
                    configs.append(rel)

    manifests.sort(key=lambda p: (p.count("/"), p.lower()))
    entrypoints.sort(key=lambda p: (p.count("/"), p.lower()))
    configs.sort(key=lambda p: (p.count("/"), p.lower()))
    manifests = manifests[:20]
    entrypoints = entrypoints[:20]
    configs = configs[:20]

    readme_name, readme_commands = extract_readme_commands(root)
    tree = build_tree(root, max_depth=max_depth, max_entries=max_tree_entries)

    languages = [
        {"language": lang, "files": cnt, "approx_lines": lang_lines[lang]}
        for lang, cnt in lang_files.most_common(10)
    ]

    return {
        "repo_name": root.name,
        "repo_path": str(root.resolve()),
        "total_scanned_files": total_files,
        "has_learning_journal": has_learning_journal,
        "readme_file": readme_name,
        "languages": languages,
        "manifests": manifests,
        "entrypoints": entrypoints,
        "key_configs_and_models": configs,
        "readme_command_blocks": readme_commands,
        "directory_tree": tree,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# Project X-Ray 体检报告：`{report['repo_name']}`",
        "",
        f"- 仓库路径：`{report['repo_path']}`",
        f"- 扫描文件总数：`{report['total_scanned_files']}`",
        f"- 已有学习进度账本（`.learning-journal.md`）：`{'是' if report['has_learning_journal'] else '否'}`",
        f"- 检测到 README：`{report['readme_file'] or '无'}`",
        "",
        "## 1. 语言与代码量分布",
        "",
    ]

    if report["languages"]:
        lines.extend(["| 语言 | 文件数 | 约略行数 |", "| :--- | :---: | :---: |"])
        for item in report["languages"]:
            lines.append(f"| {item['language']} | {item['files']} | {item['approx_lines']} |")
    else:
        lines.append("- 未识别到常见源码文件。")

    lines.extend(["", "## 2. 依赖 / 构建 / 容器清单", ""])
    if report["manifests"]:
        for m in report["manifests"]:
            lines.append(f"- `{m}`")
    else:
        lines.append("- 未检测到常见依赖清单文件。")

    lines.extend(["", "## 3. 疑似程序入口脚本", ""])
    if report["entrypoints"]:
        for ep in report["entrypoints"]:
            lines.append(f"- `{ep}`")
    else:
        lines.append("- 未检测到常见入口文件。")

    lines.extend(["", "## 4. 关键配置与模型文件（节选）", ""])
    if report["key_configs_and_models"]:
        for cfg in report["key_configs_and_models"][:20]:
            lines.append(f"- `{cfg}`")
    else:
        lines.append("- 未检测到配置文件。")

    lines.extend(["", "## 5. README 中提取的安装/运行命令片段", ""])
    if report["readme_command_blocks"]:
        for idx, block in enumerate(report["readme_command_blocks"], start=1):
            lines.append(f"### 片段 {idx}")
            lines.append("```bash")
            lines.append(block)
            lines.append("```")
            lines.append("")
    else:
        lines.append("- 未从 README 中提取到明显命令行片段。")

    lines.extend(["", "## 6. 精简目录树", "", "```text"])
    lines.extend(report["directory_tree"])
    lines.append("```")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fast read-only codebase X-ray scanner for project-mastery-tutor."
    )
    parser.add_argument("--repo", required=True, help="Path to local repository directory.")
    parser.add_argument("--out", default="", help="Optional output directory for xray.md and xray.json.")
    parser.add_argument("--max-depth", type=int, default=3, help="Max depth for directory tree (default: 3).")
    parser.add_argument("--max-tree-entries", type=int, default=120, help="Max entries in tree (default: 120).")
    args = parser.parse_args()

    repo = Path(args.repo).expanduser()
    if not repo.is_dir():
        raise SystemExit(f"Error: repository directory not found: {repo}")

    report = scan_repository(repo, max_depth=args.max_depth, max_tree_entries=args.max_tree_entries)
    markdown = render_markdown(report)

    if args.out:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "xray.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (out_dir / "xray.md").write_text(markdown, encoding="utf-8")
        print(f"Wrote {out_dir / 'xray.json'} and {out_dir / 'xray.md'} ({report['total_scanned_files']} files scanned).")
    else:
        print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
