new Vue({
  el: '#main',
  data() {
    return {
      showRecover: false,
      hasRecover: false,
      tmpOperator: '',
      tmpData: [],
      selectedOperator: '',
      page: 1,
      pageSize: 20,
      operators: [],
      BATCH_GEN: '批量生成用例',
      SAVE: '保存 Ctrl + S',
      SINGLE_GEN: '生成用例',
      cacheTableName: '',
      cacheTableData: [],
      editTable: [],
      formulaBar: {
        input: '',
        subjectId: '',
      },
      dataobj: {},
      waitCheckExcelData: [],
      multipleSelection: [],
      dialogTableVisible: false,
      utGenProgressDialogTableVisible: false,
      casePreviewDialogVisible: false,
      tableHeader: [],
      selectInputVisiable: true,
      percentage: 0,
      previewPath: '',
      succCount: 0,
      totalCount: 0,
      reqId: 0,
      isfirstUtGen: true,
      Booleanoptions: [
        {
          value: true,
          label: 'true',
        },
        {
          value: false,
          label: 'false',
        }
      ],
    }
  },
  computed: {
    total() {
      return this.editTable.length;
    },
    getTableData() {
      return this.editTable.length > this.pageSize
        ? this.editTable.slice((this.page - 1) * this.pageSize, this.page * this.pageSize)
        : this.editTable;
    }
  },

  created() {
    window.addEventListener('message', this.handleMessage);
    this.vscode = acquireVsCodeApi();
    this.vscode.postMessage({ command: 'getOperator' });
    this.vscode.postMessage({ command: 'getThemeChangeColor' });
    this.vscode.postMessage({ command: 'getLastEditData' });
  },
  watch: {
    editTable(newVal) {
      this.vscode.postMessage({ command: 'autoSaveData',
        paramObj: { data: { operator: this.selectedOperator, data: newVal } } });
    },
    percentage: {
      handler(newVal) {
        if (newVal === 100) {
          this.utGenProgressDialogTableVisible = false;
          this.dialogTableVisible = false;
          this.casePreviewDialogVisible = true;
        }
      }
    }
  },
  mounted() {},
  beforeDestroy() {
    window.removeEventListener('message', this.handleMessage);
  },
  methods: {
    handleMessage(event) {
      const message = event.data;
      switch (message.command) {
        case  'returnOperator':
          this.init(message);
          break;
        case 'returnThemeChangeColor':
          this.switchTheme(message.data);
          break;
        case 'returnLastEditData':
          this.showRecoverFunc(message.data.operator, message.data.data);
          break;
        case 'returnValidateResult':
          this.checkImportExcelData(message);
          break;
        case 'returnGenerateProgress':
          this.showUtgenProgress(message.data);
          break;
        default:
          break;
      }
    },
    onFormulaBarBlur() {
      this.formulaBar.subjectId = '';
      this.formulaBar.input = '';
    },
    selectChange(val) {
      this.selectInputVisiable = false;
      this.editTable = [this.arrayToEmptyObjectKeysArray(this.dataobj[val])];
      if (val === this.cacheTableName) {
        this.editTable = this.cacheTableData;
      }
    },
    handleClick(val) {
      this.reqId = new Date().getTime();
      if (this.isfirstUtGen) {
        this.vscode.postMessage({ command: 'generateUT',
          paramObj: { data: { operator: this.selectedOperator, cases: [val], reqId: this.reqId } }
        });
      } else {
        this.vscode.postMessage({ command: 'generateUT',
          paramObj: { data: { operator: this.selectedOperator, cases: [val], useCache: true, reqId: this.reqId } }
        });
      }
      this.utGenProgressDialogTableVisible = true;
      this.isfirstUtGen = false;
    },
    arrayToEmptyObjectKeysArray(keysArray) {
      this.tableHeader = keysArray;
      if (!keysArray) {
        return {};
      }
      const newObj = keysArray.reduce((acc, key) => {
        acc[key] = '';
        return acc;
      }, {});
      newObj.uuid = uuidv4();
      return newObj;
    },
    transformObject(obj) {
      if (!obj) {
        return [];
      }
      return Object.keys(obj).map((key => ({ key: key, label: key })));
    },
    handleClickDelete(index) {
      const realIndex = (this.page - 1) * this.pageSize + index;
      this.editTable.splice(realIndex, 1);
      this.page = Math.ceil(realIndex / this.pageSize);
      if (realIndex === 0) {
        this.page = 1;
      }
      this.cacheTableName = this.selectedOperator;
      this.cacheTableData = this.editTable;
    },
    init(val) {
      this.dataobj = val.data.operators;
      this.operators = this.transformObject(this.dataobj);
    },
    handleClickAdd(index) {
      const realIndex = (this.page - 1) * this.pageSize + index;
      const newObj = JSON.parse(JSON.stringify(this.editTable[realIndex]));
      newObj.uuid = uuidv4();
      this.editTable.splice(realIndex + 1, 0, newObj);
      this.page = Math.ceil((realIndex + 2) / this.pageSize);
      this.cacheTableName = this.selectedOperator;
      this.cacheTableData = this.editTable;
    },
    handleSizeChange(val) {
      this.pageSize = val;
    },
    handleCurrentChange(val) {
      this.page = val;
    },
    onInput(value) {
      this.formulaBar.input = value;
      this.cacheTableName = this.selectedOperator;
      this.cacheTableData = this.editTable;
    },
    onFocus(event) {
      this.formulaBar.input = event.currentTarget.value;
      this.formulaBar.subjectId = event.currentTarget.getAttribute('id');
    },
    onSubmitList() {
      this.reqId = new Date().getTime();
      if (this.isfirstUtGen) {
        this.vscode.postMessage({ command: 'generateUT',
          paramObj: { data: { operator: this.selectedOperator, cases: this.editTable, reqId: this.reqId } }
        });
      } else {
        this.vscode.postMessage({ command: 'generateUT',
          paramObj: { data: { operator: this.selectedOperator, cases: this.editTable, useCache: true, reqId: this.reqId } }
        });
      }
      this.utGenProgressDialogTableVisible = true;
      this.isfirstUtGen = false;
    },
    backSelectPage() {
      this.selectInputVisiable = true;
      this.dialogTableVisible = false;
      this.$refs.multipleTable.clearSelection();
      this.page = 1;
      this.pageSize = 20;
      this.formulaBar.input = '';
      this.formulaBar.subjectId = '';
      this.showRecover = false;
    },
    handleSelectionChange(val) {
      this.multipleSelection = val;
      if (this.multipleSelection.length > 0) {
        this.dialogTableVisible = true;
      } else {
        this.dialogTableVisible = false;
      }
    },
    closeDialogVisible() {
      this.dialogTableVisible = false;
      this.$refs.multipleTable.clearSelection();
    },
    utGenProgressCloseDialogVisible() {
      this.utGenProgressDialogTableVisible = false;
    },
    casePreviewAcceptCloseDialogVisible() {
      this.casePreviewDialogVisible = false;
      this.percentage = 0;
      this.$refs.multipleTable.clearSelection();
    },
    format(percentage) {
      return percentage === 100 ? '100%' : `${percentage}%`;
    },
    showRecoverFunc(operator, data) {
      this.hasRecover = true;
      this.tmpData = data;
      this.tmpOperator = operator;
    },
    recoverFromLastEdit() {
      this.hasRecover = false;
      this.selectedOperator = this.tmpOperator;
      this.tableHeader = this.dataobj[this.selectedOperator];
      this.editTable = this.tmpData;
      this.cacheTableName = this.selectedOperator;
      this.cacheTableData = this.editTable;
      this.selectInputVisiable = false;
    },
    updateTmpFile() {
      this.vscode.postMessage({ command: 'autoSaveData',
        paramObj: { data: { operator: this.selectedOperator, data: this.editTable } }})
    },
    onFormulaBarInput(value) {
      const subjectId = this.formulaBar.subjectId;
      if (subjectId) {
        const e = document.getElementById(this.formulaBar.subjectId);
        e.value = value;
        e.dispatchEvent(new Event('input', { data: e.value }));
      }
    },
    checkImportExcelData(value) {
      if (value.data.result) {
        this.editTable = this.waitCheckExcelData;
        this.editTable.forEach(obj => {
          obj.uuid = uuidv4();
        })
        this.cacheTableName = this.selectedOperator;
        this.cacheTableData = this.editTable;
      }
    },
    cancelUtGen() {
      this.vscode.postMessage({ command: 'cancelGenerate',
        paramObj: { reqId: this.reqId }
      })
      this.utGenProgressDialogTableVisible = false;
    },
    utGenMultipleSelection() {
      this.reqId = new Date().getTime();
      if (this.isfirstUtGen) {
        this.vscode.postMessage({ command: 'generateUT',
          paramObj: { data: { operator: this.selectedOperator, cases: this.multipleSelection, reqId: this.reqId } }
        });
      } else {
        this.vscode.postMessage({ command: 'generateUT',
          paramObj: { data: { operator: this.selectedOperator, cases: this.multipleSelection, useCache: true, reqId: this.reqId } }
        });
      }
      this.isfirstUtGen = false;
      this.percentage = 0;
      this.utGenProgressDialogTableVisible = true;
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
      this.downloadXlsx(exportExcelData, '用例数据.xlsx');
    },
    clickOptionVal(val) {
      this.selectInputVisiable = false;
      if (val.key === this.cacheTableName) {
        this.editTable = this.cacheTableData;
      } else {
        this.editTable = [this.arrayToEmptyObjectKeysArray(this.dataobj[val.key])];
      }
    },
    showUtgenProgress(progress) {
      this.succCount = progress.succCount;
      this.totalCount = progress.totalCount;
      this.previewPath = progress.previewPath;
      const val = Math.round((progress.succCount / progress.totalCount).toFixed(2) * 100);
      this.percentage = val;
      if (progress.totalCount === progress.failCount + progress.succCount) {
        this.utGenProgressDialogTableVisible = false;
        this.dialogTableVisible = false;
        this.casePreviewDialogVisible = true;
      }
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
      a.href= URL.createObjectURL(xlsxBlob);
      a.download = fileName;
      a.click();
    },
    routerPreviewCase() {
      this.vscode.postMessage({ command: 'openFile', paramObj: { filePath: this.previewPath }})
    },
    switchTheme(newPrimaryColor) {
      if (newPrimaryColor === 2 ) {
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
            border-radius: 4px;
            border: 1px solid #3C3C3C;
            color: var(--vscode-input-foreground);
            display: inline-block;
            font-size: inherit;
            height: 40px !important;
            line-height: 40px !important;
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
          `
        )
      } else {
        $('theme_css').html(
          `
          .input-select .el-input__inner {
            border-radius: 4px;
            border: 1px solid #eee;
            color: var(--vscode-input-foreground);
            display: inline-block;
            font-size: inherit;
            height: 40px;
            line-height: 40px;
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
            if(cell) {
              headers.push(cell.v)
            }
          }
          that.waitCheckExcelData = jsonData;
          that.vscode.postMessage({ command: 'validateOperator',
            paramObj: { operator: that.selectedOperator, data: { headers, data: jsonData } }
          });
        }
        reader.readAsArrayBuffer(file);
      };
      input.click();
    }
  },
});