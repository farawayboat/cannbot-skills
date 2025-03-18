


class DateTime {
    
  constructor(date = new Date()) {
      this.date = new Date(date);
  }

  // 格式化日期为指定格式
  format(formatString) {
      const year = this.date.getFullYear();
      const month = String(this.date.getMonth() + 1).padStart(2, '0');
      const day = String(this.date.getDate()).padStart(2, '0');
      const hours = String(this.date.getHours()).padStart(2, '0');
      const minutes = String(this.date.getMinutes()).padStart(2, '0');
      const seconds = String(this.date.getSeconds()).padStart(2, '0');

      return formatString
          .replace('YYYY', year)
          .replace('MM', month)
          .replace('DD', day)
          .replace('HH', hours)
          .replace('mm', minutes)
          .replace('ss', seconds);
  }
  // 获取日期部分
  getDate() {
      return this.date.getDate();
  }

  // 获取月份部分（1-12）
  getMonth() {
      return this.date.getMonth() + 1;
  }

  // 获取年份部分
  getYear() {
      return this.date.getFullYear();
  }

  // 获取小时部分
  getHours() {
      return this.date.getHours();
  }
}

class Calculator {
  constructor() {
    this.result = 0;
  }

  add(number) {
    this.result += number;
    return this;
  }

  subtract(number) {
    this.result -= number;
    return this;
  }

  multiply(number) {
    this.result *= number;
    return this;
  } 

  divide(number) {
    if (number === 0) {
      throw new Error("Cannot divide by zero");
    }
    this.result /= number;
    return this;
  }

  getResult() {
    return this.result;
  }

  reset() {
    this.result = 0;
    return this;
  }
}

class DateTimePart2 {

  // 获取星期几
  getDayOfWeek() {
    const days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    return days[this.date.getDay()];
}

// 静态方法：获取当前时间
static now() {
    return new DateTime();
}

// 静态方法：从时间戳创建 DateTime 实例
static fromTimestamp(timestamp) {
    return new DateTime(new Date(timestamp));
}

// 静态方法：从日期字符串创建 DateTime 实例
static fromString(dateString) {
    return new DateTime(new Date(dateString));
}

// 转换为字符串表示
toString() {
    return this.format('YYYY-MM-DD HH:mm:ss');
}

}