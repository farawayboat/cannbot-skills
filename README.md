# ai_assistant


#### 介绍
图灵AI代码助手是一款专为开发人员打造的智能辅助工具，旨在显著提升开发效率与代码质量。

开发者在日常项目开发中，助手快速完成代码续写、UT生成、对话问答等功能，提高工作效率与代码质量，加速项目交付。
新员工可通过助手地理解代码逻辑，快速上手项目代码，减少学习成本；资深用户可以利用助手提升代码检查、注释等工作的效率。


#### 软件架构
1. 软件由前端交互层，与后端服务层组成。

2. 前端交互层嵌入主流代码编辑器，如 Visual Studio Code 等，以插件形式存在，用户可在熟悉的编码环境中使用助手功能。通过展示代码续写建议、以及侧边栏的对话文本框，旨在方便用户使用并探索助手提供的各种功能。

3. 后端服务层采用基于神经网络的代码生成模型，提供代码补全、UT生成等代码辅助开发功能。通过后端服务的持续能力提升，不断提高前端交互层的用户体验。


#### 安装教程
##### 1.  注意事项
* 互联网空间用户请先至vscode官网下载并安装蓝版vscode, 自带的红版vscode无法搜索到图ring-assist
* 为避免冲突，如果之前已经安装了 Continue / Continue-ci 插件，请先卸载，卸载⽅法：
![输入图片说明](turing-assist/media/tTutorial_uninstall_continue.png)

##### 2.  插件安装
点击VsCode插件市场，搜索“turing-assist”，并点击安装按钮
![输入图片说明](turing-assist/media/tutorial_install_continue-ci.png)

##### 3.  插件升级
如果已经安装了 turing-assist 旧版本，希望手动升级，可参考如下步骤；
![本示例演示如何更新⾄ v0.0.3](turing-assist/media/tutorial_update_continue-ci.png)

##### 4.  插件配置
点击右下⻆⼩⻮轮，打开 Turing-assist 的配置⽂件

![输入图片说明](turing-assist/media/tutorial_config_continue-ci_step1.png)


不同VsCode版本打开配置文件的小齿轮位置不同，若无法找到，可直接在VsCode顶端搜索框中搜索“config.json”
![输入图片说明](turing-assist/media/tutorial_config_continue-ci_step2.png)


##### 5.  用户名配置
打开`config.json`文件后，将第二行的"user"字段，替换为自己的Gitee昵称。Gitee昵称查看：打开Gitee个⼈主⻚
![输入图片说明](turing-assist/media/tutorial_config_continue-ci_step3.png)

完成用户名"user"字段替换后，按Ctrl+S保存，保存成功后，下图红色高亮处白点消失，此时生效配置。


#### 使用说明

##### 1.  模型选择、快捷键
* 上述配置完成后，一般可自动识别模型类型。如未自动识别，可在 Turing-assist 中选择指定的模型
![输入图片说明](turing-assist/media/tutorial_usage_step1.png)
* 另外，用户也可自主选择续写、行内编辑（优化）模型
![输入图片说明](turing-assist/media/model_select.png)
* 快捷键查看
![输入图片说明](turing-assist/media/tutorial_usage_step6.png)


##### 2.  智能问答
* 在turing-assist的聊天框中，发送任意测试命令(如“hello”)，如果返回回答，则说明已经成功与后端服务器连接。
![输入图片说明](turing-assist/media/tutorial_usage_step3.png)
* 问答是一个**连续**的过程，模型会根据对话上文进行回答：
![持续对话](turing-assist/media/continuous_dialogue_demo.gif)
用户可在任意对话节点带上历史消息发送给模型。

##### 3.  行级续写
打开编码⽂件，`回⻋`/`空格`/`停顿`自动触发行集续写（首次可能需要等待1-3秒）：
![输入图片说明](turing-assist/media/tutorial_usage_step4.png)

若模型建议的代码符合预期，可按 `Tab`键全接纳，代码由灰色变为正常颜色(如下图)；若不符合预期，可按`Esc`键拒绝。
![输入图片说明](turing-assist/media/tutorial_usage_step5.png)
如只想接纳部分，则可以选择按词（`ctrl+→`）或者按行接纳：
![续写接纳](turing-assist/media/autocomplete_accept.gif)

##### 4.  代码优化
除问答、续写等功能外，可以基于问答使用代码优化能力。可将代码段通过鼠标右键，或快捷键`ctrl+I`或`ctrl+L`发送至聊天框，并输入个性化需求，实现多样功能。
![图片引用：https://docs.continue.dev/getting-started/overview](turing-assist/media/chat_box.gif)

示例1：代码解释，将红色高亮代码片段发送至聊天框，输入蓝色高亮个性化需求，模型输出绿色高亮回答。
![输入图片说明](turing-assist/media/tutorial_usage_step7.png)

示例2：代码注释，将红色高亮代码片段发送至聊天框，输入蓝色高亮个性化需求，模型输出绿色高亮回答(也可直接使用右键添加注释)。
![输入图片说明](turing-assist/media/tutorial_usage_step8.png)

示例3：C++转Python，将红色高亮代码片段发送至聊天框，输入蓝色高亮个性化需求，模型输出绿色高亮回答。
![输入图片说明](turing-assist/media/tutorial_usage_step9.png)

更多示例：代码生成、代码检查与优化、对话问答等。。。
![输入图片说明](turing-assist/media/tutorial_usage_step10.png)

##### 4.  多文件引用
代码优化中可将单文件的部分代码加入对话框中，插件也支持多文件加入对话框中。多次选中目标代码，并`ctrl+I`即可加入对话中：
![多文件加入对话框](turing-assist/media/multi_file_optimization.png)

##### 5. Codebase及其他检索能力
* `@Codebase`能力为以当前工程目录下所有文件作为索引库，提升问答效率和质量<br>
注意：在使用此功能之前需要检查本地代码索引库是否完成，以保证索引效果
![Codebase初始化](turing-assist/media/codebase_config.png)
使用时，在聊天框输入`@Codebase`即可：
![Codebase使用演示](turing-assist/media/codebase_use_demo.png)
* 用户可以使用其他`@`功能，自由引入各种内容至对话框中
![自由添加索引库](turing-assist/media/moreat.png)
* `@Docs`能力可以将文档站点作为索引库, 插件自带一些常见的文档站点，也支持用户自行配置
![docs自支持文档站点](turing-assist/media/docs_select.png)
[具体使用方式可参考](https://zhuanlan.zhihu.com/p/23008145933)

##### 6.  昇腾算子UT用例生成（UTGEN）
`打开c或者c++文件` -> `右键菜单turing-assist` -> `选择算子` -> `选择昇腾算子` -> `打开编辑UT用例页面` -> `选择算子` -> `导入算子或编辑算子` -> `分批生成UT代码` -> `预览代码` -> `插入代码`
![UTGen用例生成功能演示](turing-assist/media/UTGen_use_sample.gif)

如果不使用UTGen相关功能，则只需在主机的vscode中安装Turing-assist插件即可，远程Linux/WSL环境中不需要安装插件。<br/>
如果需要在远程Linux/WSL环境中使用UTGen功能，则需要如下步骤：<br/>
`主机安装Turing-assist`->`WSL环境安装Turing-assist`->`WSL环境中更新UTGen的user配置`

#### Change Log
2025-03-21: 新增config可视化配置，新增模型Think过程，同步开源continue插件特性

2025-02-25: 接入DeepSeek-R1模型

2025-02-12: 新增utGen访问模型IP可配能力

2025-01-17: 修复UTGen能力在WSL的特定环境下无法正常使用的情况

2025-01-06: 新增WSL环境下使用UTGen能力指导

2024-12-26: 新增昇腾算子UT用例生成

2024-12-11：更新使用教程，初版wiki教程搭建，后续教程在wiki端更新

2024-12-11：更新 config.json 中user字段，以便提示输入gitee昵称

2024-12-04: 更新 config.json 以⽀持多⾏续写

2024-11-22：Turing-assist 插件升级为 v0.0.3 ,本次升级将统计⽤户使⽤信息

2024-11-18: 更新后端服务器环境

2024-11-16: 新增 Turing-assist 安装⽅法，可以⽤于收集模型性能，其余功能与Continue相同

2024-10-31: 不再需要登录远程服务器，也不需要端⼝转发
