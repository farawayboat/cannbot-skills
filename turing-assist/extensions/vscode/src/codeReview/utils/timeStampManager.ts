export class TimestampManager {
    public static getFormattedTimestamp(): string {
        const now = new Date();
        
        const year = now.getFullYear();
        const month = String(now.getMonth() + 1).padStart(2, '0');
        const day = String(now.getDate()).padStart(2, '0');
        const hours = String(now.getHours()).padStart(2, '0');
        const minutes = String(now.getMinutes()).padStart(2, '0');
        const seconds = String(now.getSeconds()).padStart(2, '0');
        
        return `${year}${month}${day}${hours}${minutes}${seconds}`;
    }
    
    public static formatDateToTimestamp(date: Date): string {
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const day = String(date.getDate()).padStart(2, '0');
        const hours = String(date.getHours()).padStart(2, '0');
        const minutes = String(date.getMinutes()).padStart(2, '0');
        const seconds = String(date.getSeconds()).padStart(2, '0');
        
        return `${year}${month}${day}${hours}${minutes}${seconds}`;
    }

    public static formatUnixTimestamp(timestamp: number): string {
        return this.formatDateToTimestamp(new Date(timestamp));
    }

    public static generateTimestampFilename(
        prefix: string = '', 
        suffix: string = '', 
        extension: string = 'txt'
    ): string {
        const timestamp = this.getFormattedTimestamp();
        
        let filename = '';
        if (prefix) {
            filename += `${prefix}_`;
        }
        
        filename += timestamp;
        
        if (suffix) {
            filename += `_${suffix}`;
        }
        
        filename += `.${extension}`;
        
        return filename;
    }
    
    public static parseFormattedTimestamp(timestamp: string): Date | null {
        if (timestamp.length !== 14) {
            return null;
        }
        
        const year = parseInt(timestamp.substring(0, 4), 10);
        const month = parseInt(timestamp.substring(4, 6), 10) - 1; // 月份从0开始
        const day = parseInt(timestamp.substring(6, 8), 10);
        const hours = parseInt(timestamp.substring(8, 10), 10);
        const minutes = parseInt(timestamp.substring(10, 12), 10);
        const seconds = parseInt(timestamp.substring(12, 14), 10);
        
        return new Date(year, month, day, hours, minutes, seconds);
    }

    public static isValidTimestamp(timestamp: string): boolean {
        if (timestamp.length !== 14) {
            return false;
        }
        
        // 检查是否全部为数字
        if (!/^\d+$/.test(timestamp)) {
            return false;
        }
        
        // 简单的日期验证
        const year = parseInt(timestamp.substring(0, 4), 10);
        const month = parseInt(timestamp.substring(4, 6), 10);
        const day = parseInt(timestamp.substring(6, 8), 10);
        
        return year >= 1000 && month >= 1 && month <= 12 && day >= 1 && day <= 31;
    }
}