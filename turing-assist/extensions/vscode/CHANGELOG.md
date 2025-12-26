CANN-ASSIST插件版本变更说明

[使用指导](https://gitee.com/ascend/ai_assistant/blob/master/README.md)

## [0.0.5] - 2025.12.27
### Changed

- 新增日志记录置信度功能，优化utWorkFlow
- 创建文档检查接口禁用分块传输
- 增加代码检视UI界面，提升功能易用性

### Fixed
- 修复偶现服务端报告bundary问题
- 修复文档生成功能在某些场景无法退出的问题


## [0.0.4] - 2025.12.12
### Added

- 新增代码检视、文档生成、文档检查和UT生成功能

### Changed

- 优化seed-coder-8b续写模板


## [0.0.3] - 2025-11-20
### Changed

- 行内续写能力下线
- 排除json/txt/xml/yaml/md文件提供续写能力
- 续写prompt优化，预测延时增加到1s


## [0.0.2] - 2025-11-13
### Added

- AI assistant for CANN based on continue tag v1.1.3-vscode


## [0.0.1] - 2025-11-12
### Added

- 支持用户自定义模型选择、参数配置
- 支持智能问答
- 支持行级续写
- 支持代码优化
- 支持多文件引用
- 支持Codebase能力