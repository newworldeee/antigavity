---
name: github-project-scout
description: >-
  General-purpose, reusable skill for discovering, comparing, and deterministically
  scoring GitHub open-source projects across any technical domain (robotics, AI/ML,
  CV, LLM, backend, frontend, embedded, systems, etc.). First surveys sub-directions
  and presents a pros/cons/difficulty/time comparison table so the user picks a
  direction before repo hunting, then filters out outdated or buggy repos and scores
  candidates with a standalone Python script tailored to the user's hardware, cloud
  GPU willingness, skill level, and resume goals.
---

# GitHub Project Scout（通用开源项目探索与打分助手）

帮助用户在任意技术领域中，先选对**细分方向**，再从 GitHub 找到**能快速跑通、Bug 少、不过时、能写进简历、适配自身硬件与基础**的优质开源项目，并用确定性 Python 脚本客观打分排序。

默认中文输出，保留英文技术术语、仓库名和可执行命令。

## Operating Principles

1. **先定方向，再找仓库**：除非用户已经明确锁定极具体的细分方向并要求直接搜仓库，否则必须先做“方向探索 + 对比选择 Gate”，避免方向选错白忙活。
2. **用现实约束过滤“网红大坑”**：不迷信 Star 数量；优先考虑**可快速跑通、近期活跃维护、依赖干净、与用户硬件/云算力匹配、有清晰改造空间**的项目。
3. **AI 负责语义调研，Python 负责确定性算分**：绝不凭感觉给候选仓库排名，必须把结构化字段写入 JSON 后调用内置的 `scripts/score_candidates.py` 计算总分并引用明细。
4. **Git-first 与最小闭环**：给出可执行 `git clone` 与最小冒烟测试（Smoke Test）路径，以及 1–2 个能写进简历的增量改造点。

---

## Workflow

### Phase 1: 需求画像提取（Intake）

先从用户消息中提取已知约束，不要机械重复询问用户已经说过的条件：

- **目标领域 / 载体**：例如四足机器人（含具体硬件型号）、大模型应用、CV、Web 后端等。
- **硬件与算力条件**：本地 CPU / GPU 及显存大小、操作系统（Windows / Linux / WSL2）、是否接受租云 GPU（如 AutoDL）训练或仿真。
- **个人技术基础**：已掌握的语言与框架、是否为新手/小白。
- **核心诉求**：快速跑通、Bug 少、技术不过时、能写进简历、是否需要真机部署等。
- **避雷项（Avoid Tags）**：用户明确不想碰的技术、环境或高风险坑点。

如缺少 1–3 个直接影响选型的关键信息（例如具体硬件型号、是否要求真机联调、时间预算），统一放到 **Phase 2 的结尾**一起向用户确认，不要来回多轮拉扯。

---

### Phase 2: 领域方向探索 & 交互式分流 Gate

在开始搜具体仓库之前，先联网调研该领域近 1–2 年的开源生态与主流落地路线，整理出 **3–5 个适合用户当前基础的细分方向**。

必须以**对比表格**呈现每个方向：

| 维度 | 必须说明的内容 |
| :--- | :--- |
| **细分方向** | 方向名 + 用大白话一句话说清核心做什么 |
| **优点 & 简历含金量** | 为什么值得做、面试官看重什么 |
| **缺点 & 常见坑点** | 哪一步最容易卡住、有哪些隐性门槛 |
| **新手难度** | 1–5 星评级，结合用户基础说明 |
| **预计跑通时间** | 跑通最小 Demo（仿真或真机）的合理耗时 |
| **硬件 / 云 GPU 需求** | 明确说明用户当前本地配置够不够用、哪一步需要租云 GPU |

表格之后必须给出：
1. **明确的最优推荐**：结合用户的配置和基础，指出**当前最推荐先切入哪 1 个方向**，并说明理由（可附“进阶路线”）。
2. **向用户提问（暂停等待选择）**：
   - 请用户从上述方向中选 1 个（或自定义方向）；
   - 顺带补问 1–3 个影响后续精确检索的关键问题（例如具体设备型号、是否先跑仿真再上真机、时间预算等）。

**硬规则**：完成 Phase 2 后**必须暂停等待用户回复**，拿到用户选定的方向后再进入 Phase 3。

---

### Phase 3: 候选仓库深度检索与红线初筛（Repo Discovery）

用户确认方向和补充信息后，联网检索 **3–5 个真实、可访问的 GitHub 开源仓库**。优先考察：

- 官方开源组织仓库或近 1 年仍在活跃维护的主流社区项目；
- README 有明确安装/运行命令、预训练权重、示例数据或 Docker/Conda 路径；
- 明确核对 `repo_url`、`stars`、`last_commit`、许可证、依赖生态（如 Ubuntu/ROS2/Isaac Lab/MuJoCo/PyTorch）、显存需求与已知坑点。

读取 `references/selection-rubric.md` 逐项核对**评分细则**与**一票否决淘汰红线**。

---

### Phase 4: 结构化 JSON + Python 确定性打分（Deterministic Scoring）

将筛选出的候选仓库写入 `candidates.json`（可选写入 `profile.json` 记录用户避雷标签 `avoid_tags` 和加分偏好 `prefer_tags`），然后运行本技能自带的零依赖 Python 评分脚本：

```bash
python "<skill_dir>/scripts/score_candidates.py" --candidates candidates.json --out reports/project-scout
```

如果存在用户偏好/避雷配置，加上 `--profile profile.json`：

```bash
python "<skill_dir>/scripts/score_candidates.py" --candidates candidates.json --profile profile.json --out reports/project-scout
```

脚本会基于 6 个固定维度（满分 100）计算总分，并自动根据 `last_commit` 日期和 `stars` 计算时效分、扣减避雷项罚分、标记淘汰项目，生成：
- `ranking.json`（完整结构化打分明细）
- `ranking.md`（人类可读对比表格与推荐结论）

向用户汇报时，**必须直接展示脚本输出的分数、分项明细与结论（主选 / 备选 / 淘汰）**，绝不口头捏造分数。

---

### Phase 5: 最小跑通路线 & 简历改造建议

针对最终的**主选项目**（以及备选方案），交付可执行落地方案：

1. **环境与算力分工**：说清哪些步骤在本地电脑做（如代码阅读、轻量化推理/仿真/真机 SDK 联调），哪些步骤租云 GPU 做（如大规模并行训练），并估算大致成本。
2. **Git-first 最小跑通步骤**：给出 `git clone` 命令和最小冒烟测试（Smoke Test）流程，解释关键命令与参数含义。
3. **1–2 个能写进简历的改造点**：给出新手做得动、面试讲得清的增量改动（如换地形/调奖励函数、加可视化评估脚本、接入真机闭环、补充对比实验指标）。

---

## Bundled Resources

- `references/selection-rubric.md`：6 维度评分标准、避雷扣分规则与一票否决淘汰红线。
- `scripts/score_candidates.py`：零外部依赖的 Python 3.9+ 确定性打分脚本，输出 `ranking.json` 和 `ranking.md`。
