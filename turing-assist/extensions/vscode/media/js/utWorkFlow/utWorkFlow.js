new Vue({
  el: '#main',
  data() {
    return {
      selectedOperator: 'op_host',
      operatorsType: [],
      // 算子名称
      operator_Name: '',
      SAVE: '保存 Ctrl + S',
      editTable: [],
      waitCheckExcelData: [],
      pageType: window.pageType,
      operatorName: window.operatorName,
      activeTab: 'createTable', // 默认激活的 tab
      createTableIsShow: false,
      activeName: 'first',
      tableIsShow: false,
      //展示的table
      tableData: []
    }
  },

  created() {
    // 根据页面类型设置显示状态
    this.tableIsShow = this.pageType === 'isShowTable';
    this.activeName = this.tableIsShow ? 'second' : 'first';
    this.createTableIsShow = !this.tableIsShow;

    if (!this.tableIsShow) {
      this.operator_Name = this.operatorName;
    }

    // 添加消息监听器
    window.addEventListener('message', this.handleMessage);

    // 初始化 VS Code API 并发送消息
    this.vscode = acquireVsCodeApi();
    this.vscode.postMessage({ command: 'getThemeChangeColor' });
    this.vscode.postMessage({ command: 'getUtWorkFlowData' });

    // 初始化编辑表格数据
    this.editTable = [{
      case_name: '',
      shape: '',
      dtype: '',
      layout: ''
    }];

    this.operatorsType = [
       {
        key: 'op_api',
        label: 'op_api'
      },
      {
        key: 'op_host',
        label: 'op_host'
      },
      {
        key: 'op_kernel',
        label: 'op_kernel'
      },
    ];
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
        case 'returnValidateResult':
          this.checkImportExcelData(message);
          break;
        case 'returnValData':
          this.updatePageAndOperator(message.data)
          break;
        case 'returnUtWorkFlowData':
          this.showUtWorkTable(message.data)
          break;
        default:
          break;
      }
    },

    // 下载utcode
    handleEdit(row) {
      this.vscode.postMessage({
        command: 'downloadUtCode',
        paramObj: { data: row }
      });
    },
    // 刷新数据
    refreshTable() {
      this.vscode.postMessage({ command: 'getUtWorkFlowData' });
    },
    // 取消发送
    handleCancel(row) {
      this.vscode.postMessage({
        command: 'sendCancel',
        paramObj: { data: row }
      });
    },
    // 删除记录
    handleDelete(row) {
      this.vscode.postMessage({
        command: 'deleteRecord',
        paramObj: { data: row }
      });
    },
    // 查看详情
    handleDetail(row) {
      this.vscode.postMessage({
        command: 'searchDetail',
        paramObj: { data: row }
      });
    },
    handleClickTab(tab) {
      const isViewTask = tab.label === '查看ut任务';
      if(isViewTask) {
         this.vscode.postMessage({ command: 'getUtWorkFlowData' });
      }
      this.tableIsShow = isViewTask;
      this.createTableIsShow = !isViewTask;
    },

    showUtWorkTable(data) {
      this.tableData = data
    },

    handleClickDelete(index) {
      this.editTable.splice(index, 1);
    },


    handleClickAdd(index) {
      const newObj = JSON.parse(JSON.stringify(this.editTable[index]));
      newObj.uuid = uuidv4();
      this.editTable.splice(index + 1, 0, newObj);
    },

    checkImportExcelData(value) {
      if (value.data.result) {
        this.editTable = this.waitCheckExcelData;
        this.editTable.forEach(obj => {
          obj.uuid = uuidv4();
        })
      }
    },
    updatePageAndOperator(data) {
      const isShowTable = data.pageType === 'isShowTable';
      this.tableIsShow = isShowTable;
      this.createTableIsShow = !isShowTable;
      this.activeName = isShowTable ? 'second' : 'first';
      if (!isShowTable) {
        this.operator_Name = data.operatorName.trim();
      }
    },
    autoSaveTableInfo() {
      let exportExcelData = [];
      exportExcelData.push(this.tableHeader);
      this.editTable.forEach(element => {
        const filteredObj = Object.assign({}, element);
        delete filteredObj.uuid;
        const arr = Object.values(filteredObj);
        exportExcelData.push(arr);
      });
      this.downloadXlsx(exportExcelData, '模板数据.xlsx');
    },

    downloadXlsx(dataList, fileName) {
      const stringToBuff = (str) => {
        let buf = new ArrayBuffer(str.length);
        let view = new Uint8Array(buf);
        for (let i = 0; i !== str.length; ++i) {
          view[i] = str.charCodeAt(i) & 0xff;
        }
        return buf;
      }
      let workbook = XLSX.utils.book_new();
      let worksheet = XLSX.utils.aoa_to_sheet(dataList);
      XLSX.utils.book_append_sheet(workbook, worksheet, 'sheet1');

      let xlsxBlob = new Blob(
        [
          stringToBuff(XLSX.write(workbook, { bookType: 'xlsx', bookSST: false, type: 'binary' }))
        ],
        { type: '' }
      );
      const a = document.createElement('a');
      a.href = URL.createObjectURL(xlsxBlob);
      a.download = fileName;
      a.click();
    },
    createUtWorkFlow() {
      if (this.operator_Name === '') {
        this.$message({
          message: '算子名称不能为空',
          type: 'warning'
        });
        return;
      }
      this.vscode.postMessage({
        command: 'createUtWorkFlow', paramObj: {
          op_type: this.selectedOperator,
          operator_name: this.operator_Name,
          input_tensors: this.editTable
        }
      })

    },

    switchTheme(newPrimaryColor) {
      if (newPrimaryColor === 2) {
        $('#theme_css').html(
          `.el-textarea__inner {
            background-color: #3C3C3C !important;
            border: 1px solid gray;
            color: var(--vscode-input-foreground);
          }
          .el-table th,
          .el-table tr {
            background-color: #3C3C3C !important;
          }
          .el-table td,
          .el-table th.is-leaf {
            border-bottom: 1px solid gray;
            border-right: 1px solid gray;
          }
          .el-dialog,
          .el-pager li {
            background: #3C3C3C;
          }
          .el-pagination button:disabled {
            background-color: #3C3C3C;
          }
          .el-checkbox__inner {
            border: 1px solid #DCDFE6;
            background-color: #3C3C3C;
            z-index: 1; 
          }
          .el-pagination .btn-next,
          .el-pagination .btn-prev {
            background: center center no-repeat #3C3C3C;
          }
          .el-table .cell, .el-table--border  td:first-child .cell, .el-table--border th:first-child .cell {
            padding-left: 10px;
          }
          .el-pagination__total {
            margin-right: 10px;
            font-weight: 400;
            color: var(--vscode-input-foreground);
          }
          .el-select-dropdown {
            background-color: #3C3C3C;
          }
          .el-table {
            border: 1px solid gray;
          }
          .el-table--border td,
          .el-table--border th,
          .el-table__body-wrapper .el-table--border.is-scrolling-left~.el-table__fixed {
            border-right: 1px solid gray;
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
          .input-select .el-input__inner {
            background-color: #3C3C3C !important;
            border: 1px solid #3C3C3C;
            color: var(--vscode-input-foreground);
            display: inline-block;
            font-size: inherit;
            height: 26px !important;
            line-height: 26px !important;
            outline: 0;
            padding: 0 15px;
            -webkit-transition: border-color .2s cubic-bezier(0.645, 0.045, 0.355, 1);
            transition: border-color .2s cubic-bezier(0.645, 0.045, 0.355, 1);
            width: 100%;
          }
          .el-input__inner {
            background-color: #3C3C3C;
          }
          .start {
            color: #ffffff;
          }
          .plus {
            color: #ffffff;
          }
          .minus {
            color: #ffffff;
          }
          .numberColor {
            color: #ffffff;
          }
          .casePreviewAccept .el-dialog__body {
            color: #ffffff;
          }
          .el-dialog, .el-pager li {
            color: #ffffff;
          }
          .el-select-dropdown__item {
            color: #ffffff;
          }
          .el-select-dropdown__item.hover, .el-select-dropdown__item:hover {
            background-color: #1e1e1e;
          }
         .table .el-table .el-table__empty-block {
            background-color: #3C3C3C;
         }
          `
        )
      } else {
        $('#theme_css').html(
          `
          .input-select .el-input__inner {
            border-radius: 4px;
            border: 1px solid #eee;
            color: var(--vscode-input-foreground);
            display: inline-block;
            font-size: inherit;
            height: 26px;
            line-height: 26px;
            outline: 0;
            padding: 0 15px;
            -webkit-transition: border-color .2s cubic-bezier(0.645, 0.045, 0.355, 1);
            transition: border-color .2s cubic-bezier(0.645, 0.045, 0.355, 1);
            width: 100%;
          }
          .numberColor {
            color: blue;
          }
          .utGenMultipleSelectionDialog {
            background-color: #fff;
            color: #3C3C3C;
            border: 1px solid gray;
          }
          .table .el-table tr{
            color: #000;
          }
          `
        )
      }
    },
    importExcel() {
      const that = this;
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = '.xlsx, .xls';
      input.onchange = (e) => {
        const file = e.target.files[0];
        const reader = new FileReader();
        reader.onload = (evt) => {
          const data = new Uint8Array(evt.target.result);
          const workbook = XLSX.read(data, { type: 'array' });
          const sheetName = workbook.SheetNames[0];
          const jsonData = XLSX.utils.sheet_to_json(workbook.Sheets[sheetName]);
          const sheet = workbook.Sheets[sheetName];
          const range = XLSX.utils.decode_range(sheet['!ref']);
          const headers = [];

          for (let C = range.s.c; C <= range.e.c; C++) {
            const cell = sheet[XLSX.utils.encode_cell({ r: 0, c: C })];
            if (cell) {
              headers.push(cell.v)
            }
          }
          that.waitCheckExcelData = jsonData;
          that.vscode.postMessage({
            command: 'validateOperator',
            paramObj: { operator: that.selectedOperator, data: { headers, data: jsonData } }
          });
        }
        reader.readAsArrayBuffer(file);
      };
      input.click();
    }
  },
});