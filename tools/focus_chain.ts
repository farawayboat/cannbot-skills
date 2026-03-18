/// <reference path="../env.d.ts" />
import { tool } from "@opencode-ai/plugin"
import DESCRIPTION from "./focus_chain.txt"

const store = new Map<string, {
  todos: TaskTodo[]
  createdAt: number
  updatedAt: number
}>()

const locks = new Map<string, Promise<void>>()

interface TaskTodo {
  id: string
  content: string
  status: "pending" | "in_progress" | "completed" | "blocked"
  priority: "high" | "medium" | "low"
  dependencies: string[]
  reflection?: string
  createdAt: number
  updatedAt: number
}

function generateId() {
  return `task_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

function getSessionTodos(sessionID: string) {
  if (!store.has(sessionID)) {
    store.set(sessionID, {
      todos: [],
      createdAt: Date.now(),
      updatedAt: Date.now()
    })
  }
  return store.get(sessionID)!
}

async function withLock<T>(sessionID: string, fn: () => T | Promise<T>): Promise<T> {
  const currentLock = locks.get(sessionID) || Promise.resolve()
  
  let releaseLock: () => void
  const newLock = new Promise<void>(resolve => {
    releaseLock = resolve
  })
  
  locks.set(sessionID, newLock)
  
  await currentLock
  
  try {
    return await fn()
  } finally {
    releaseLock!()
    if (locks.get(sessionID) === newLock) {
      locks.delete(sessionID)
    }
  }
}

export default tool({
  description: DESCRIPTION,
  args: {
    action: tool.schema.enum(["write", "read", "status", "reflect", "clear"]).describe(
      "操作类型：write=创建或更新任务, read=读取任务列表, status=查看进度, reflect=添加反思, clear=清空任务"
    ),
    todos: tool.schema.array(
      tool.schema.object({
        id: tool.schema.string().optional().describe("任务ID（更新时必填，新建时留空）"),
        content: tool.schema.string().describe("任务内容描述"),
        status: tool.schema.enum(["pending", "in_progress", "completed", "blocked"]).optional(),
        priority: tool.schema.enum(["high", "medium", "low"]).optional(),
        dependencies: tool.schema.array(tool.schema.string()).optional().describe("依赖的任务ID列表"),
        reflection: tool.schema.string().optional().describe("反思备注"),
      })
    ).optional().describe("任务列表（write 操作必填）"),
    reflection: tool.schema.string().optional().describe("反思内容（reflect 操作必填）"),
  },
  async execute(args, ctx) {
    return withLock(ctx.sessionID, async () => {
      const session = getSessionTodos(ctx.sessionID)

      switch (args.action) {
        case "write": {
          if (!args.todos?.length) {
            return "错误：write 操作需要提供 todos 数组"
          }

          const newTodos = [...session.todos]

          for (const todo of args.todos) {
            if (todo.id) {
              const idx = newTodos.findIndex(t => t.id === todo.id)
              if (idx >= 0) {
                newTodos[idx] = {
                  ...newTodos[idx],
                  ...todo,
                  updatedAt: Date.now()
                }
              }
            } else {
              newTodos.push({
                id: generateId(),
                content: todo.content,
                status: todo.status ?? "pending",
                priority: todo.priority ?? "medium",
                dependencies: todo.dependencies ?? [],
                reflection: todo.reflection,
                createdAt: Date.now(),
                updatedAt: Date.now()
              })
            }
          }

          session.todos = newTodos
          session.updatedAt = Date.now()
          return formatTodos(session.todos)
        }

        case "read": {
          return formatTodos(session.todos)
        }

        case "status": {
          const stats = {
            total: session.todos.length,
            completed: session.todos.filter(t => t.status === "completed").length,
            in_progress: session.todos.filter(t => t.status === "in_progress").length,
            pending: session.todos.filter(t => t.status === "pending").length,
            blocked: session.todos.filter(t => t.status === "blocked").length,
          }
          const progress = stats.total > 0 
            ? Math.round((stats.completed / stats.total) * 100) 
            : 0
          
          return [
            `📊 进度: ${progress}% (${stats.completed}/${stats.total})`,
            `✅ 已完成: ${stats.completed}`,
            `🔄 进行中: ${stats.in_progress}`,
            `⏳ 待处理: ${stats.pending}`,
            `🚫 已阻塞: ${stats.blocked}`,
            "",
            "当前任务:",
            ...session.todos.filter(t => t.status === "in_progress").map(t => 
              `  → [${t.id}] ${t.content}`
            )
          ].join("\n")
        }

        case "reflect": {
          if (!args.reflection) {
            return "错误：reflect 操作需要提供反思内容"
          }
          const inProgress = session.todos.find(t => t.status === "in_progress")
          if (inProgress) {
            inProgress.reflection = args.reflection
            inProgress.updatedAt = Date.now()
            return `已为 [${inProgress.id}] 添加反思: ${args.reflection}`
          }
          return "未找到进行中的任务，无法添加反思"
        }

        case "clear": {
          store.delete(ctx.sessionID)
          return "已清空当前会话的所有任务"
        }
      }
    })
  }
})

function formatTodos(todos: TaskTodo[]): string {
  if (todos.length === 0) {
    return "当前会话暂无任务"
  }
  
  const statusIcon: Record<string, string> = {
    pending: "⏳",
    in_progress: "🔄",
    completed: "✅",
    blocked: "🚫"
  }
  
  const priorityIcon: Record<string, string> = {
    high: "🔴",
    medium: "🟡",
    low: "🟢"
  }

  return todos.map(t => {
    const dep = t.dependencies.length > 0 ? ` (依赖: ${t.dependencies.join(", ")})` : ""
    const ref = t.reflection ? `\n    💭 ${t.reflection}` : ""
    return [
      `${statusIcon[t.status]} ${priorityIcon[t.priority]} [${t.id}]`,
      `    ${t.content}${dep}${ref}`
    ].join("\n")
  }).join("\n\n")
}
