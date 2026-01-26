/**
 * 最简单的共享状态管理器
 * 没有订阅者模式，只有基本的get/set
 */
export class SimpleSharedState {
    private static instance: SimpleSharedState;
    private state: Map<string, any> = new Map();
    
    private constructor() {}
    
    static getInstance(): SimpleSharedState {
        if (!SimpleSharedState.instance) {
            SimpleSharedState.instance = new SimpleSharedState();
        }
        return SimpleSharedState.instance;
    }
    
    // 设置值
   async set(key: string, value: any): Promise<void> {
        this.state.set(key, value);
    }
    
    // 获取值
   async get(key: string, defaultValue?: any): Promise<any> {
        return this.state.get(key) ?? defaultValue;
    }
    

     // 删除值
   async delete(key: string): Promise<any> {
        return this.state.delete(key);
    }
    
     // 检查是否存在
    has(key: string): boolean {
        return this.state.has(key);
    }
    
     // 清空所有状态
   async clear(): Promise<void> {
        this.state.clear();
    }
}

// 导出单例实例
export const sharedState = SimpleSharedState.getInstance();