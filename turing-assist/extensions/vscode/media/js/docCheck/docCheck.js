new Vue({
  el: '#main',
  data() {
    return {
      selectedOperator: '',
      operators: [
        {
          key: 'checkResult',
          label: '检查结果'
        },
        {
          key: 'checkRule',
          label: '检查规则'
        }
      ],
      editTables: [],
      checkResultTables: [],
      selectInputVisiable: true,
      pageType: window.pageType // 从全局变量获取页面类型
    }
  },
  mounted() {
    this.selectInputVisiable = false;
    this.selectedOperator = this.pageType;
  },
  created() {
    window.addEventListener('message', this.handleMessage);
    this.vscode = acquireVsCodeApi();
    this.vscode.postMessage({ command: 'getThemeChangeColor' });
    // 请求检查规则的数据
    this.vscode.postMessage({ command: 'getCheckRulesData' })
    // 请求检查结果的数据
    this.vscode.postMessage({ command: 'getCheckResults' })
  },
  beforeDestroy() {
    window.removeEventListener('message', this.handleMessage);
  },
  methods: {
    handleMessage(event) {
      const message = event.data;
      switch (message.command) {
        case 'returnThemeChangeColor':
          this.switchTheme(message.data);
          break;
        case 'returnCheckRulesData':
          this.generateTable(message);
          break;
        case 'returnCheckResults':
          this.generateCheckResultTable(message);
          break;
        case 'returnStatus':
          this.showPage(message);
          break;
        default:
          break;
      }
    },

    selectChange() {
      this.selectInputVisiable = false;
    },
    clickOptionVal(val) {
      this.selectInputVisiable = false;
      if(val.key === `checkResult`) {
      // 请求检查结果的数据
      this.vscode.postMessage({ command: 'getCheckResults' })
      }
    },
    showPage(data) {
      this.selectInputVisiable = false;
      this.selectedOperator = data.data
    },
    generateTable(data) {
      this.editTables = data.data
    },
    generateCheckResultTable(data) {
      this.checkResultTables = data.data;
    },
    deleteReport(data) {
      this.vscode.postMessage({ command: 'deleteReport' ,paramObj: data })
    },
    downloadReport(data) {
      this.vscode.postMessage({ command: 'downloadReport' ,paramObj: data })
    },
    backSelectPage() {
      this.selectInputVisiable = true;
    },
    refreshTable() {
      this.vscode.postMessage({ command: 'getCheckResults' })
    },
    formatDate(dateString) {
    const date = new Date(dateString);
    // 添加8小时（8 * 60 * 60 * 1000 毫秒）
    const beijingTime = new Date(date.getTime() + 8 * 60 * 60 * 1000);
    
    return beijingTime.toLocaleString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false
     });
    },

    switchTheme(newPrimaryColor) {
      if (newPrimaryColor === 2) {
       $('#theme_csss').html(
         `.el-table tr {
            background-color: #3C3C3C;
            color: #FFF;
          }
          .el-table th.el-table__cell {
            background-color: #3C3C3C;
            color: #FFF;
          }
          .el-table tbody tr:hover>td {
            background-color: #3C3C3C !important;
          }
          .el-table tbody tr.hover-row.current-row>td,
          .el-table tbody tr.hover-row.el-table__row--striped.current-row>td,
          .el-table tbody tr.hover-row.el-table__row--striped>td,
          .el-table tbody tr.hover-row>td {
            background-color: #3C3C3C !important;
          }
          .el-select-dropdown__item {
            color: #ffffff;
          }
          .el-select-dropdown__item.hover, .el-select-dropdown__item:hover {
            background-color: #1e1e1e;
          }
          .el-input__inner {
            background-color: #3C3C3C;
            color: var(--vscode-input-foreground);
          }
          .el-checkbox__inner {
            border: 1px solid #DCDFE6;
            background-color: #3C3C3C;
          }
          .el-select-dropdown {
            background-color: #3C3C3C;
          }
          .el-table__empty-block {
            background-color: #3C3C3C;
         }
          `
       )
      } else {
        $('#theme_csss').html(
          `
          `
        )
      }
    }
  },
});