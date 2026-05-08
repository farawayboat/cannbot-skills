# AscendC Kernel Generator

生成、验证和持续改进 AscendC 自定义算子的技能项目，基于 multi-kernel-bench 构建。

## 安装

```bash
cd ~/.claude/skills   # 或 ~/.codex/skills
git clone https://gitcode.com/KernelHive/ascend-kernel-generator.git
```

## 评估回路部署

```bash
# 进入 skill 目录
cd ~/.claude/skills/ascend-kernel-generator

# 安装依赖
pip install -r scripts/multi-kernel-bench/requirements.txt
pip install fastapi uvicorn pydantic

# 启动验证服务
python scripts/multi-kernel-bench/verify_server.py --host 0.0.0.0 --port 23457
```

## 使用方式

### 单个算子生成

在 Claude Code 或 Codex 中调用 skill，直接描述算子需求。Agent 会自动完成 Torch 参考实现生成、AscendC 代码生成、验证、结果保存等全流程，无需人工干预：

```
请帮我生成一个add算子，计算两个张量的逐元素加法。
```

## 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `ASCEND_SKILL_ROOT` | Skill 安装根目录 | 自动推断 |
| `ASCEND_VERIFY_URL` | 验证服务地址 | `http://127.0.0.1:23457/verify` |

## 依赖要求

- Python 3.7+
- PyTorch
- AscendC 开发环境
- CANN 工具链

## 相关文档

- [SKILL.md](./SKILL.md)：Skill 完整技术文档（算子格式、API 参考、完整工作流等）
- [WORKFLOW.md](./WORKFLOW.md)：流程图、内部组件说明与故障排除
- [VERIFY_SERVICE.md](./VERIFY_SERVICE.md)：HTTP 验证服务接口文档
