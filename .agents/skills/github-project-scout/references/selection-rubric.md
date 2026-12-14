# GitHub Project Selection Rubric（通用开源项目评分与淘汰标准）

在 Phase 3 检索出 3–5 个候选仓库后，按此标准为每个仓库填写 `candidates.json` 字段，再交由 `scripts/score_candidates.py` 进行确定性算分。

---

## 一、6 大核心打分维度（总分 100）

| 维度字段 | 分值范围 | 高分信号 | 低分 / 风险信号 |
| :--- | :--- | :--- | :--- |
| `runnable_score`（可快速跑通性） | `-10` ~ `25` | 有清晰的一步步安装文档、提供预训练权重/示例数据/Docker、支持最小 Smoke Test；跑不通直接给负分 | 缺依赖说明、只有论文或架构图、必须从零准备海量数据、关键脚本缺失 |
| `low_bug_score`（低 Bug 与工程质量） | `0` ~ `15` | 官方仓库或结构清晰、依赖版本锁定、Issue 有回复/修复记录、社区复现反馈良好 | Issue 区大量“安装报错/无法运行”长期无人管、硬编码路径严重、代码杂乱 |
| `freshness_score`（时效性与活跃度） | `0` ~ `15`（**由脚本自动计算**） | 脚本按 `last_commit` 自动算：半年内更新得 10 分，1 年内得 7 分，2 年内得 3 分，超 2 年得 0 分；外加 `stars` 社区信号（最多 5 分） | 2 年以上无人维护、基于已淘汰框架/老版本 CUDA 或老版本库 |
| `resume_value_score`（简历含金量与改造空间） | `0` ~ `20` | 技术栈贴合当前行业主流、系统链路完整（可讲清输入输出与核心算法）、容易做可量化对比实验或工程增强 | 玩具级 Demo、只是套壳调现成接口、改无可改、面试官一问原理就露馅 |
| `hardware_fit_score`（硬件与云 GPU 适配度） | `0` ~ `15` | 本地显卡/CPU 能直接跑推理或轻量仿真；重训练支持平滑迁移到租用云 GPU（如单卡 4090/A100），且成本可控 | 强依赖多机多卡、需要极罕见专用硬件、或本地完全无法测试且云端环境极难配置 |
| `beginner_fit_score`（新手友好度与文档质量） | `0` ~ `10` | 语言栈贴合用户基础（如 Python/PyTorch/C）、目录清晰、有中文/英文保姆级教程或案例库 | 纯晦涩底层代码无注释、跨 4–5 种陌生工具链且无入门引导 |

---

## 二、避雷扣分与偏好加分（可选 `profile.json`）

- **`avoid_tags`（避雷扣分）**：候选项目的 `risk_tags` 每命中 1 个用户避雷项，扣 **8 分**，并在输出报告中标出具体避雷命中原因。
- **`prefer_tags`（轻度偏好加分）**：候选项目的 `tags` 命中用户正向偏好，每命中 1 个加 **2 分**（上限 **6 分**，且最终总分封顶 100），避免偏好喧宾夺主盖过“能跑通”和“不过时”。

---

## 三、一票否决淘汰红线（`knockout_reasons`）

只要满足任意一条，直接在 `knockout_reasons` 中写明原因，脚本会将其标记为 **`淘汰 (Eliminated)`** 并排在末尾：

1. **不可获取的前置依赖**：强依赖私有数据集、闭源权重、付费企业授权或已下线服务，普通开发者无法复现。
2. **严重过时且已失效**：超过 2 年未维护，且依赖已被彻底废弃的旧系统/旧框架（无社区替代维护分支）。
3. **超出资源天花板**：即使租用常见单卡云 GPU（如 RTX 4090 / A100）也无法完成最小路径验证。
4. **货不对板 / 不可读**：仓库里只有宣传视频、PDF、编译后二进制文件或无法运行的碎片脚本。

---

## 四、`candidates.json` 字段示例

```json
[
  {
    "name": "example-repo",
    "repo_url": "https://github.com/org/example-repo",
    "direction": "强化学习运动控制",
    "license": "BSD-3-Clause",
    "stars": 420,
    "last_commit": "2026-09-15",
    "runnable_score": 22,
    "low_bug_score": 13,
    "resume_value_score": 18,
    "hardware_fit_score": 13,
    "beginner_fit_score": 8,
    "tags": ["python", "pytorch", "isaac-lab", "sim2real", "official"],
    "risk_tags": ["needs-linux"],
    "knockout_reasons": [],
    "minimal_run_path": "云 GPU 跑 Isaac Lab 训练 -> 本地 MuJoCo 验证 -> SDK 下发真机",
    "resume_mod_ideas": [
      "新增复杂地形课程学习并对比成功率曲线",
      "增加域随机化参数提升 Sim2Real 稳定性"
    ],
    "notes": "官方维护，文档和部署链路完整。"
  }
]
```

## 五、`profile.json` 字段示例（可选）

```json
{
  "user_goal": "四足机器人快速跑通并写进简历",
  "prefer_tags": ["python", "pytorch", "official", "sim2real"],
  "avoid_tags": ["multi-gpu-only", "abandoned", "closed-data"]
}
```
