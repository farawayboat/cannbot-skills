import chalk from 'chalk';
// import Table from 'cli-table3';
import { Telemetry } from 'core/util/posthog';
import gradient from 'gradient-string';
import ora from 'ora';
import * as vscode from 'vscode';
import {
  Canndoc,
  createCanndoc,
} from "../../../../core/canndoc/index";
import {
  GenerateResult,
  GenerationProgress,
  Operator,
} from "../../../../core/canndoc/types";
import { logger } from "./docGenOutputLogger";

export class CannDoc {
  private canndoc: Canndoc | null = null;
  private operators: Operator[] = [];
  public exit: boolean = false;

  async run(filePath: string): Promise<void> {
    Telemetry.capture(
      "docGenerate", 
      {
        docGenReqCount: 1,
        allDocGenCount: 0,
        success: 0
      }, 
      true
    );
    
    this.showBanner();
    this.canndoc = await createCanndoc();
    await this.autoScan(filePath);
    await this.interactiveMode(filePath);
  }

  private showBanner(): void {
    const banner = `
 ██████╗ █████╗ ███╗   ██╗███╗   ██╗██████╗  ██████╗  ██████╗
██╔════╝██╔══██╗████╗  ██║████╗  ██║██╔══██╗██╔═══██╗██╔════╝
██║     ███████║██╔██╗ ██║██╔██╗ ██║██║  ██║██║   ██║██║     
██║     ██╔══██║██║╚██╗██║██║╚██╗██║██║  ██║██║   ██║██║     
╚██████╗██║  ██║██║ ╚████║██║ ╚████║██████╔╝╚██████╔╝╚██████╗
 ╚═════╝╚═╝  ╚═╝╚═╝  ╚═══╝╚═╝  ╚═══╝╚═════╝  ╚═════╝  ╚═════╝
    `;
    logger.show(gradient.vice(banner));
    logger.show(gradient.vice('\n  🚀 CANN算子文档自动生成工具 v1.0.0'));
    logger.show(chalk.green('      ') + gradient.cristal('Powered by CodeWiki开发团队'));
    logger.show(chalk.green('      ') + gradient.cristal('Copyright © 2012 软件工程能力中心\n'));
  }

  private async autoScan(filePath: string): Promise<void> {
    // const spinner = ora('正在扫描算子目录...').start();
    logger.show('⏳ 正在扫描算子目录...');

    try {
      this.operators = await this.canndoc!.scanOperators(filePath);
      // spinner.succeed(`扫描完成，找到 ${chalk.green.bold(this.operators.length)} 个算子`);
      logger.show(`✅ 扫描完成，找到 ${this.operators.length} 个算子`);

      if (this.operators.length > 0) {
        await this.canndoc!.scanner.saveScanResults(this.operators);
        this.displayOperatorsTable(this.operators);
      } else {
        logger.show(chalk.yellow('\n⚠️  未找到任何算子\n'));
      }
    } catch (error) {
      // spinner.fail('扫描失败');
      logger.show('❌ 扫描失败');
      console.error(chalk.red(`错误: ${(error as Error).message}\n`));
      logger.show(chalk.red(`错误: ${(error as Error).message}\n`));
      this.operators = [];
    }
  }

  private padRight(str: string, length: number): string {
    return (str + ' '.repeat(length)).substring(0, length);
  }

  private truncatePath(str: string, maxLen: number): string {
    if (str.length <= maxLen) return str;
    const half = Math.floor((maxLen - 3) / 2);
    return str.substring(0, half) + '...' + str.substring(str.length - half);
  }

  private displayOperatorsTable(operators: Operator[]): void {
    const indexWidth = 5;
    const nameWidth = 30;
    const pathWidth = 40;

    const horizontalLine = `+${'-'.repeat(indexWidth+2)}+${'-'.repeat(nameWidth+2)}+${'-'.repeat(pathWidth+2)}+`;
    logger.show(horizontalLine);
    
    const header = `| ${this.padRight('序号', indexWidth-2)} | ${this.padRight('算子名称', nameWidth-3)} | ${this.padRight('路径', pathWidth-2)} |`;
    logger.show(header);
    logger.show(horizontalLine);

    operators.forEach((op, index) => {
      const indexStr = String(index + 1);
      const nameStr = this.truncatePath(op.name, nameWidth);
      const pathStr = this.truncatePath(op.path, pathWidth);
      
      const row = `| ${this.padRight(indexStr, indexWidth)} | ${this.padRight(nameStr, nameWidth)} | ${this.padRight(pathStr, pathWidth)} |`;
      logger.show(row);
    });

    logger.show(horizontalLine);
  }

  private async interactiveMode(filePath: string): Promise<void> {
    // let exit = false;

    while (!this.exit) {
      const selectedItem  = await vscode.window.showQuickPick([
        { label: '📝 生成指定算子文档', value: 'generate_single' },
        { label: '📦 批量生成算子文档', value: 'generate_batch' },
        { label: '🔄 重新扫描算子', value: 'rescan' },
        { label: '⚙️ 配置管理', value: 'config' },
        { label: '❌ 退出', value: 'exit' }
      ], {
          placeHolder: '请选择操作:'
      });

      const action = selectedItem ? selectedItem.value : null;
      switch (action) {
        case 'rescan':
          await this.autoScan(filePath);
          break;
        case 'generate_single':
          await this.generateSingleDoc();
          break;
        case 'generate_batch':
          await this.generateBatchDocs();
          break;
        case 'config':
          await this.configManagement();
          break;
        case 'exit':
          this.exit = true;
          logger.show(chalk.cyan('\n👋 谢谢使用，再见!\n'));
          break;
      }
    }
  }

  private async generateSingleDoc(): Promise<void> {
    if (this.operators.length === 0) {
      logger.show(chalk.yellow('\n⚠️  未找到算子，请先扫描\n'));
      return;
    }

    try {
      const selectedOperator   = await vscode.window.showQuickPick(
        this.operators.map((op, index) => ({ 
          label: `${index + 1}. ${op.name}`, 
          value: op.name 
        })), {
          placeHolder: '请选择要生成文档的算子:'
      });

      if (!selectedOperator) {
        vscode.window.showWarningMessage('未选择算子，操作已取消');
        return;
      }
      const operatorName = selectedOperator!.value;

      const operator = this.operators.find(op => op.name === operatorName)!;
      const spinner = ora(`正在生成算子文档: ${operator.name}`).start();
      logger.show(`📝 正在生成算子文档: ${operator.name}`);

      const result = await this.canndoc!.generateDoc(operator, {
        stream: true,
        onProgress: (progress: GenerationProgress) => {
          spinner.text = progress.message;
        },
        onStream: (chunk: string) => {
          if (spinner.isSpinning) {
            spinner.stop();
            logger.show(chalk.cyan('\n📝 生成文档中...\n'));
            logger.show(chalk.gray('─'.repeat(60)));
          }
          process.stdout.write(chalk.white(chunk));
        }
      });

      Telemetry.capture(
        "docGenerate", 
        {
          docGenReqCount: 0,
          allDocGenCount: 1,
          success: 1
        }, 
        true
      );

      logger.show(chalk.green(`✨ 文档已保存至: ${result.outputPath}\n`));
    } catch (error) {
      console.error(chalk.red(`\n错误: ${(error as Error).message}\n`));
    }
  }

  private async generateBatchDocs(): Promise<void> {
    if (this.operators.length === 0) {
      logger.show(chalk.yellow('\n⚠️  未找到算子，请先扫描\n'));
      return;
    }

    try {
      const selectedItems  = await vscode.window.showQuickPick(
        this.operators.map((op, index) => ({ 
          label: `${index + 1}. ${op.name}`, 
          value: op.name,
          picked: false,
        })), {
          placeHolder: '请选择要生成文档的算子:',
          canPickMany: true,  
      });

      if (!selectedItems) {
        vscode.window.showWarningMessage('操作已取消');
        return;
      }
      const selectedOperators = selectedItems!.map(item => item.value);

      const selectedOps = this.operators.filter(op => 
        selectedOperators.includes(op.name)
      );

      logger.show(chalk.cyan(`\n准备为 ${selectedOps.length} 个算子生成文档...\n`));

      await this.canndoc!.generateDocs(selectedOps, {
        stream: false,
        onOperatorStart: (op: Operator, index: number, total: number) => {
          logger.show(chalk.blue(`\n[${index + 1}/${total}] 处理: ${op.name}`));
        },
        onOperatorComplete: (op: Operator, result: GenerateResult) => {
          Telemetry.capture(
            "docGenerate", 
            {
              docGenReqCount: 0,
              allDocGenCount: 1,
              success: 1
            }, 
            true
          );
          
          logger.show(chalk.green(`  ✓ 完成: ${result.outputPath}`));
        },
        onOperatorError: (op: Operator, error: Error) => {
          logger.show(chalk.red(`  ✗ 失败: ${error.message}`));
        }
      });

      logger.show(chalk.green('\n✨ 批量生成完成!\n'));
    } catch (error) {
      console.error(chalk.red(`\n错误: ${(error as Error).message}\n`));
    }
  }

  private async configManagement(): Promise<void> {
    const selectedItem = await vscode.window.showQuickPick([
      { label: '查看当前配置', value: 'view' },
      { label: '编辑排除目录', value: 'edit_exclude' },
      { label: '编辑扫描深度', value: 'edit_depth' },
      { label: '编辑生成提示词', value: 'edit_prompt' },
      { label: '返回', value: 'back' }
    ], {
      placeHolder: '配置管理:',
      ignoreFocusOut: false
    });

    if (!selectedItem) {
      vscode.window.showWarningMessage('操作已取消');
      return;
    }
    const configAction = selectedItem!.value;

    switch (configAction) {
      case 'view':
        this.viewConfig();
        break;
      case 'edit_exclude':
        await this.editExcludeDirs();
        break;
      case 'edit_depth':
        await this.editScanDepth();
        break;
      case 'edit_prompt':
        await this.editPrompt();
        break;
    }
  }

  private viewConfig(): void {
    logger.show(chalk.cyan('\n📋 当前配置:\n'));

    const config = this.canndoc!.config;
    logger.show(chalk.gray('\n扫描配置:'));
    logger.show(`  最大扫描深度: ${chalk.green(config.get('scan.maxDepth'))}`);
    logger.show(`  排除目录: ${chalk.green(config.get('scan.excludeDirs').join(', '))}`);

    logger.show(chalk.gray('\n生成配置:'));
    logger.show(`  最大上下文Token数: ${chalk.green(config.get('generation.maxTokens'))}`);
    logger.show(`  温度: ${chalk.green(config.get('generation.temperature'))}`);

    logger.show(chalk.gray('\n配置文件位置:'));
    logger.show(`  ${chalk.green(config.getConfigPath())}\n`);
  }

  private async editExcludeDirs(): Promise<void> {
    const currentDirs = this.canndoc!.config.get('scan.excludeDirs');
    const newDirs = await vscode.window.showInputBox({
      prompt: '输入排除目录 (逗号分隔):',
      value: currentDirs.join(', '),
    });

    const dirs = newDirs!.split(',').map((d: string) => d.trim()).filter((d: string) => d);
    this.canndoc!.config.set('scan.excludeDirs', dirs);
    await this.canndoc!.config.save();

    logger.show(chalk.green('\n✓ 配置已更新\n'));
  }

  private async editScanDepth(): Promise<void> {
    const currentDepth = this.canndoc!.config.get('scan.maxDepth');
    const newDepth = await vscode.window.showInputBox({
      prompt: '输入最大扫描深度 (1-10):',
      value: currentDepth.toString(),
      validateInput: (input) => {
        const num = Number(input)
        if (num < 1 || num > 10) {
          return '深度必须在 1-10 之间';
        }
        return null;
      }
    });

    this.canndoc!.config.set('scan.maxDepth', newDepth);
    await this.canndoc!.config.save();

    logger.show(chalk.green('\n✓ 配置已更新\n'));
  }

  private async editPrompt(): Promise<void> {
    logger.show(chalk.cyan('\n📝 编辑生成提示词\n'));
    logger.show(chalk.yellow('提示词文件位置: ') + chalk.green(this.canndoc!.config.getPromptPath()));
    logger.show(chalk.gray('请使用文本编辑器直接编辑该文件\n'));

    const userChoice = await vscode.window.showInformationMessage(
      '是否重新加载提示词配置?',
      { modal: true },
      '是',
      '否'
    );
    
    let reload: boolean | undefined;
    
    if (userChoice === '是') {
        reload = true;
    } else if (userChoice === '否') {
        reload = false;
    } else {
        reload = undefined;
        vscode.window.showWarningMessage('操作已取消');
    }

    if (reload) {
      try {
        await this.canndoc!.config.loadPrompt();
        logger.show(chalk.green('\n✓ 提示词配置已重新加载\n'));
      } catch (error) {
        logger.show(chalk.red(`\n✗ 重新加载失败: ${(error as Error).message}\n`));
      }
    }
  }
}