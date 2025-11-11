<div align="center">

![CANN Logo](media/CANN_logos/readme.png)

**Your AI assistant for CANN**

<div align="center">

<a target="_blank" href="https://opensource.org/licenses/Apache-2.0" style="background:none">
    <img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" style="height: 22px;" />
</a>

<p></p>

<h1 align="center">CANN-ASSIST</h1> 

<div align="center">

<div align="left">

## 介绍
CANN-ASSIST是一款专为CANN社区开发人员打造的AI辅助工具，旨在显著提升开发效率与代码质量。

开发者在日常项目开发中，助手快速完成代码续写、UT生成、对话问答等功能，提高工作效率与代码质量，加速项目交付。
新员工可通过助手地理解代码逻辑，快速上手项目代码，减少学习成本；资深用户可以利用助手提升代码检查、注释等工作的效率。

## 软件架构
1. 软件由前端交互层，与后端服务层组成。

2. 前端交互层嵌入主流代码编辑器，如 Visual Studio Code 等，以插件形式存在，用户可在熟悉的编码环境中使用助手功能。通过展示代码续写建议、以及侧边栏的对话文本框，旨在方便用户使用并探索助手提供的各种功能。

3. 后端服务层采用基于神经网络的代码生成模型，提供代码补全、UT生成等代码辅助开发功能。通过后端服务的持续能力提升，不断提高前端交互层的用户体验。

## 插件登录与配置
### 1. 插件登录
插件**登陆后才提供完整问答、续写等模型服务**，使用GitCode账户进行登陆。

点击右上⻆小齿轮，点击登录按键，允许使用Gitcode登录并打开外部网站。
![输入图片说明](/media/cann-assist/tutorial_login_step1.png)

<!-- ![输入图片说明](/media/cann-assist/tutorial_login_step2.png) -->

跳转至外部网站进行Gitee账户授权，并重定向回vscode完成登录
![输入图片说明](/media/cann-assist/tutorial_login_step3.png)

<!-- ![输入图片说明](/media/cann-assist/tutorial_login_step4.png) -->

### 2. 插件配置

* 点击右上⻆⼩⻮轮后，选中打开 CANN-ASSIST 的配置⽂件
![输入图片说明](/media/cann-assist/tutorial_config_step1.png)


* 不同VsCode版本打开配置文件的小齿轮位置不同，若无法找到，可直接在VsCode顶端搜索框中搜索“config.json”

* 打开`config.json`文件后，将第二行的"user"字段，替换为自己的Gitee昵称。Gitee昵称查看：打开Gitee个⼈主⻚
![输入图片说明](/media/cann-assist/tutorial_config_step3.png)

* 完成用户名"user"字段替换后，按Ctrl+S保存，保存成功后，生效配置。

## 使用说明

### 1.  模型选择、快捷键

* 上述配置完成后，一般可自动识别模型类型。如未自动识别，可在 CANN-ASSIST 中选择指定的模型
![输入图片说明](/media/cann-assist/tutorial_usage_step1.png)

* 另外，用户也可自主选择续写、行内编辑（优化）模型
![输入图片说明](/media/cann-assist/model_select.png){width=10px}

* 快捷键查看
![输入图片说明](/media/cann-assist/tutorial_usage_step6.png)


### 2.  智能问答
* 在CANN-ASSIST的聊天框中，发送任意测试命令(如“hello”)，如果返回回答，则说明已经成功与后端服务器连接。
![输入图片说明](/media/cann-assist/tutorial_usage_step3.png)

* 问答是一个**连续**的过程，模型会根据对话上文进行回答：
<!-- ![持续对话](/media/cann-assist/continuous_dialogue_demo.gif) -->

* 用户可在任意对话节点带上历史消息发送给模型。

### 3.  行级续写
* 打开编码⽂件，`回⻋`/`空格`/`停顿`自动触发行集续写（首次可能需要等待1-3秒）：
![输入图片说明](/media/cann-assist/tutorial_usage_step4.png)
* 若模型建议的代码符合预期，可按 `Tab`键全接纳，代码由灰色变为正常颜色(如下图)；若不符合预期，可按`Esc`键拒绝。
![输入图片说明](/media/cann-assist/tutorial_usage_step5.png)
* 如只想接纳部分，则可以选择按词（`ctrl+→`）或者按行接纳：
<!-- ![续写接纳](/media/cann-assist/autocomplete_accept.gif) -->

### 4.  代码优化
除问答、续写等功能外，可以基于问答使用代码优化能力。可将代码段通过鼠标右键，或快捷键`ctrl+I`或`ctrl+L`发送至聊天框，并输入个性化需求，实现多样功能。
<!-- ![图片引用：https://docs.continue.dev/getting-started/overview](/media/cann-assist/chat_box.gif) -->

示例1：代码解释，将红色高亮代码片段发送至聊天框，输入蓝色高亮个性化需求，模型输出绿色高亮回答。
![输入图片说明](/media/cann-assist/tutorial_usage_step7.png)

示例2：代码注释，将红色高亮代码片段发送至聊天框，输入蓝色高亮个性化需求，模型输出绿色高亮回答(也可直接使用右键添加注释)。
![输入图片说明](/media/cann-assist/tutorial_usage_step8.png)

示例3：C++转Python，将红色高亮代码片段发送至聊天框，输入蓝色高亮个性化需求，模型输出绿色高亮回答。
![输入图片说明](/media/cann-assist/tutorial_usage_step9.png)

更多示例：代码生成、代码检查与优化、对话问答等。。。
![输入图片说明](/media/tutorial_usage_step10.png)

### 5.  多文件引用
代码优化中可将单文件的部分代码加入对话框中，插件也支持多文件加入对话框中。多次选中目标代码，并`ctrl+I`即可加入对话中：
![多文件加入对话框](/media/cann-assist/multi_file_optimization.png)

### 6. Codebase检索能力
* `@Codebase`能力为以当前工程目录下所有文件作为索引库，提升问答效率和质量<br>
注意：在使用此功能之前需要检查本地代码索引库是否完成，以保证索引效果
![Codebase初始化](/media/cann-assist/codebase_config.png)
使用时，在聊天框输入`@Codebase`即可：
![Codebase使用演示](/media/cann-assist/codebase_use_demo.png)
* 用户可以使用其他`@`功能，自由引入各种内容至对话框中
[具体使用方式可参考](https://zhuanlan.zhihu.com/p/23008145933)


## License

[Apache 2.0 © 2025 CANN-ASSIST Dev, Inc.](../../LICENSE)