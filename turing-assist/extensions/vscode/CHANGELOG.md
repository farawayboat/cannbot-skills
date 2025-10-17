Turing-assist插件版本变更说明

[使用指导](https://gitee.com/ascend/ai_assistant/blob/master/README.md)

## [0.2.3] - 2025-10-17
### Fixed

- 修复python语言无法正确续写的问题

## [0.2.2] - 2025-09-30

### Added

- 问答、续写模型配置云化

### Changed

- 优化aixcoder_7b续写prompt
- aixcoder_7b续写tokens扩大到16K

## [0.2.1] - 2025-08-30

### Added

- 记录prompt及模型返回结果至本地
- 新增aixcoder_7b续写模型

### Changed

- 下线`git diff`功能，降低插件cpu占比
- 增加aixcoder_7b_base返回最大tokens长度

### Fixed

- 修复互联网空间无法正常上报用户行为的问题

## [0.2.0] - 2025-08-08

### Added

- 续写模型新增aixcoder_7b_base、DeepSeek-V3, 下线Qwen3-32B
- 对话模型新增DeepSeek-V3, 下线Qwen3-32B

### Changed
- 新增行内续写打开按钮，默认关闭行内续写

## [0.1.7] - 2025-07-17

### Fixed

- 修复Qwen3-32B模型无法代码补全

## [0.1.6] - 2025-07-11

### Changed

- 调整DeepSeekV2.5模型至Qwen3-32B

## [0.1.5] - 2025-06-07

### Changed
- 支持收集互联网空间用户行为

## [0.1.3] - 2025-5-16

### Changed

- DeepseekV2.5改为DeepseekV2.5-W8A8模型

## [0.1.2] - 2025-4-21

### Added
- UTGEN: 适配MatmulReduceScatterV2、FlashAttentionScore、FlashAttentionScoreGrad算子

## [0.1.1] - 2025-4-14

### Changed
- DeepSeek-R1模型思维链升级中，暂时关闭问答思维链

## [0.1.0] - 2025-3-21

### Added
- 新增config可视化配置
- 新增模型Think过程

### Changed
- 变更R1模型域名及V2.5模型IP
- 变更插件图标及名字
- 同步开源continue插件特性

## [0.0.10] - 2025-03-10

### Changed
- 更新插件图标

## [0.0.9] - 2025-02-25

### Added
- 接入DeepSeek-R1模型

## [0.0.8] - 2025-02-12

### Added
- 新增utGen访问模型IP可配能力

### Changed
- config文件更新user字段即时生效

## [0.0.7] - 2025-01-17

### Fixed
- 修复UTGen能力在WSL的特定环境下无法正常使用的情况

## [0.0.6] - 2025-01-06

### Fixed
- 修复行级续写抓取代码行数异常的问题

## [0.0.5] - 2025-01-03

### Changed
- “自动补全”的上下文阅读行为不再作为“智能问答”行为上报

### Fixed
- 修复安装插件无法正常生成congfig文件的问题
- 修复Linux环境下插件不可用的问题

## [0.0.4] - 2024-12-26

### Added
- 新增UTGen能力，支持统计“UTGen请求次数”、“用户数量”、“最大prompt长度(字符)”、“平均prompt长度(字符)”、“平均请求时长(秒)”、“UT生成请求session数量”、“UT生成请求session采纳数量”、“UT生成请求session直接采纳率”指标
- 新增continue-ci插件版本使用统计

### Changed
- 默认```config```文件更新DeepSeek-V2.5配置，支持强制刷新```title```、```model```、```provider```、```apiBase```字段

## [0.0.3] - 2024-11-22

### Added
- ```config```文件支持配置```user```字段，支持按照gitee昵称统计具体使用人
- 支持用户行为收集，支持统计“用户量”、“具体使用人/IP地址”、“申请次数”、“接纳次数”、“接纳次数占比”、“使用场景”、“响应时长”、“生成代码行数”、“接纳代码行数”、“代码行接纳率”指标

