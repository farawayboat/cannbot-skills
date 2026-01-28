## 插件发布流程
### 1、发布前准备
#### 1.1、确保CHANGELOG已合入、tag已打
- CHANGELOG中需包含变更点以及插件新版本号（`cann-assist/extensions/vscode/package.json`），[参考PR](https://gitee.com/ascend/ai_assistant/pulls/24)<br>
- 确保[tag](https://gitee.com/ascend/ai_assistant/tags)已打
![tags](media/develop/tags.png)
#### 1.2、确保Windows及Linux开发环境中，工程已拉取最新代码，新特性测试验证完毕
- 插件要服务Windows及Linux环境，因此在发布及开发过程中，两个环境都要进行搭建及测试(**注意**修改GUI相关时，调试会即时生效，而打包任务重不会生效，需要先执行*install-all-dependencies*任务)
- 推荐使用Windows环境并搭建WSL环境
- **发布前必须测试完整**。发布后版本不可取消、回退，即使再新发补丁版本，用户也可以下载到问题版本
#### 1.3、确保发布环境已经登录vsce
- 控制台执行`vsce ls-publishers`,确认发布者`CANN-PUB`已登录
***注意：Windows及Linux环境均需要确认***
![vsce_publishers](media/develop/vsce_publishers.png)
- 若未登录，则在两个环境中分别执行`vsce login CANN-PUB`，`Access Token`请找陈攀获取
### 2、发布
发布请再次确认package.json中的版本号无问题

#### 2.1、Windows环境发布
- 切换目录：`cd cann-assist\extensions\vscode`
- 发布Windows版本：`vsce publish --no-dependencies --target win32-x64 win32-arm64`
#### 2.2、Linux环境发布
- 切换目录：`cd cann-assist\extensions\vscode`
- 发布Linux版本：`vsce publish --no-dependencies --target linux-x64`
### 3、发布后确认
- 发布成功之后，可在[插件管理](https://marketplace.visualstudio.com/manage/publishers/cann-pub)查看，新发布的版本需要等待验证(5至10分钟)
![publish](media/develop/publish.png)
- 验证成功后，新版本的插件正式会在插件市场生效
![CANN-ASSIST-v0.0.5](media/develop/CANN-ASSIST-v0.0.5.png)

## 插件本地部署与调试
### 1、下载代码
- 从Gitcode拉取cann-assist/cann分支最新[插件代码](https://gitcode.com/cann-dev/cann-assist)
![Gitcode-cann-assist](media/develop/Gitcode-cann-assist.png)

### 2、本地环境搭建和依赖安装
#### 2.1、版本要求
    "vscode": "^1.70.0",
    "node": ">=20.11.0"
#### 2.2、安装nodejs环境
- [nodejs安装地址](https://nodejs.org/dist)
- 本地终端分别输入`node -v`和`npm -v`，正常输出版本号，说明安装成功
![nodejs-install](media/develop/nodejs-install.png)
#### 2.3、依赖安装
- 打开工程目录，切换到cann-assist目录下：`cd cann-assist/turing-assist`
- 打开VSCode命令面板`ctrl/cmd+shift+p`，并选择`Task: Run Task`，然后选择`install-all-dependencies`
![install-independencies](media/develop/install-independencies.png)
依赖安装大概耗时5-10分钟，安装失败可能是npm源或网络代理等原因导致。
- 也可以选择自行安装依赖，分别在`core`、`gui`、`extensions/vscode`、`binary`目录下执行`npm install`。
### 3、运行调试
- 打开`Run and Debug`面板，下拉选择`Launch Extension`，点击启动按钮
![launch-extension](media/develop/launch-extension.png)
- 调试模式会打开一个新的Host VSCode窗口，并安装了调试的插件
![host-vscode](media/develop/host-vscode.png)
- 只有对GUI的更改会实时反馈在Host VSCode窗口中，其余变更都需要重启调试`ctrl/cmd+shift+p`，选择重新加载窗口`Developer: Reload Window`