# MC2 专用资产

本目录保存 MC2 算子开发所需的参考文档、阶段说明和骨架模板。

## 内容说明

- `REFERENCE.md`：MC2 开发总规范，作为唯一参考入口
- `stage1-host.md` 至 `stage5-verify.md`：各阶段详细说明
- `skeleton/new_op/`：新算子的标准骨架，用于 Stage 1 起步
- `README.md`：当前说明文档

## 与 Skill 的关系

`SKILL.md` 负责流程调度和阶段切换；`references/` 负责存放具体规范与阶段说明。

## 说明

- MC2 仅作为 AscendC 场景下的子集能力存在
- 每个阶段完成后都需要用户确认
- 用户可以从任一阶段直接开始
