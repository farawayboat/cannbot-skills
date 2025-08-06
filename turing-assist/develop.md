## 插件发布流程
### 1、发布前准备
#### 1.1、确保CHANGELOG已合入、tag已打
- CHANGELOG中需包含变更点以及插件新版本号（`turing-assist/extensions/vscode/package.json`），[参考PR](https://gitee.com/ascend/ai_assistant/pulls/24)<br>
- 确保[tag](https://gitee.com/ascend/ai_assistant/tags)已打
![tags](media/develop/tags.png)
#### 1.2、确保Windows及Linux开发环境中，工程已拉取最新代码，新特性测试验证完毕
- 插件要服务Windows及Linux环境，因此在发布及开发过程中，两个环境都要进行搭建及测试(**注意**修改GUI相关时，调试会即时生效，而打包任务重不会生效，需要先执行*install-all-dependencies*任务)
- 推荐使用Windows环境并搭建WSL环境
- **发布前必须测试完整**。发布后版本不可取消、回退，即使再新发补丁版本，用户也可以下载到问题版本
#### 1.3、确保发布环境已经登录vsce
- 控制台执行`vsce ls-publishers`,确认发布者`turing-ci`已登录
***注意：Windows及Linux环境均需要确认***
![vsce_publishers](media/develop/vsce_publishers.png)
- 若未登录，则在两个环境中分别执行`vsce login turing-ci`，`Access Token`请找陈攀获取
### 2、发布
发布请再次确认package.json中的版本号无问题

#### 2.1、Windows环境发布
- 切换目录：`cd turing-assist\extensions\vscode`
- 发布Windows版本：`vsce publish --no-dependencies --target win32-x64 win32-arm64`
#### 2.2、Linux环境发布
- 切换目录：`cd turing-assist\extensions\vscode`
- 发布Linux版本：`vsce publish --no-dependencies --target linux-x64`
### 3、发布后确认
- 发布成功之后，可在[插件管理](https://marketplace.visualstudio.com/manage/publishers/turing-ci)查看，新发布的版本需要等待验证(5至10分钟)
![verify](media/develop/verify.png)
- 验证成功后，新版本的插件正式会在插件市场生效
![continue-ci-v0.0.8](media/develop/continue-ci-v0.0.8.png)
