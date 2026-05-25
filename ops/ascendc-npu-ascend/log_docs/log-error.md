# log-error（错误修复记录）

> 使用方式：每个问题保留一个独立小节，按时间顺序追加。  
> 记录原则：先事实、后分析、再结论；所有命令与路径尽量可复现。

---

## [YYYY-MM-DD HH:mm] 问题标题（例如：ATC 编译失败）

### 1. 背景

- 任务阶段：环境准备 / OM 编译 / INT8 校准 / 推理验证 / 性能评测
- 相关模型与版本：
- 运行环境：OS / Python / CANN / 驱动 / 设备型号
- 关联文档：`mig_docs/mig-report.md` / `mig_docs/environment.md`

### 2. 现象与报错

- 触发命令：
  ```bash
  # 在此粘贴真实命令
  ```
- 关键报错（原文，建议保留前后文）：
  ```text
  # 在此粘贴错误日志片段
  ```
- 首次出现时间：
- 影响范围：

### 3. 复现条件

- 必要输入（模型/数据/配置）：
- 前置条件（环境变量、依赖版本、目录结构）：
- 最小复现步骤（1,2,3...）：

### 4. 已尝试方案（按时间）

| 时间 | 操作 | 结果 | 结论 |
|------|------|------|------|
|      |      |      |      |

### 5. 根因分析

- 直接原因：
- 深层原因：
- 是否属于环境问题 / 配置问题 / 模型问题 / 代码问题：

### 6. 最终修复方案

- 修复动作：
- 变更文件与命令：
- 回滚方式（若修复失败）：

### 7. 验证结果

- 验证命令：
  ```bash
  # 在此粘贴验证命令
  ```
- 验证输出摘要（成功标准是否满足）：
- 是否需要进一步观察（是/否）：

### 8. 后续行动

- [ ] 同步更新 `mig_docs/mig-report.md`
- [ ] 同步更新 `mig_docs/compare.md`（若涉及精度/性能）
- [ ] 更新相关文档或 Runbook（含 `mig_docs/environment.md` 与 `scripts/environment-setup-objectives.md` 约定），避免重复问题
- [ ] **已同步 skill 经验仓**：在 `skill/experience/cases/` 新增脱敏摘要条目，并更新 `skill/experience/README.md` 索引（见 [part-11-experience-repository.md](../skill/part-11-experience-repository.md)）
- [ ] 其他：

---

## 附：常见问题分类标签（可选）

- `ENV`：环境与依赖（Python/CANN/驱动）
- `ATC`：编译相关（输入输出、shape、算子）
- `INT8`：校准与量化
- `RUNTIME`：加载/推理运行时
- `PERF`：性能不达标
- `ACCURACY`：精度回归
