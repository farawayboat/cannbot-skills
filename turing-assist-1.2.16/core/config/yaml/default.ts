import { AssistantUnrolled } from "@continuedev/config-yaml";

const builtinMcpServers = [
  {
    name: "Sequential Thinking",
    command: "npx",
    args: ["-y", "@modelcontextprotocol/server-sequential-thinking"],
    type: "stdio" as const,
  },
  {
    name: "Zhipu Web Search",
    url: "https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=${process.env.ZHIPU_MCP_TOKEN || 'PLACEHOLDER_TOKEN'}",
    type: "sse" as const,
  }
];

export const defaultConfigYaml: AssistantUnrolled = {
  models: [],
  context: [],
  name: "Local Config",
  version: "1.0.0",
  schema: "v1",
  mcpServers: builtinMcpServers,
};

export const defaultConfigYamlJetBrains: AssistantUnrolled = {
  models: [],
  context: [],
  name: "Local Config",
  version: "1.0.0",
  schema: "v1",
  mcpServers: builtinMcpServers,
};

export function replaceMcpTokensFromObs(obsConfig: any): void {
  if (!obsConfig || !obsConfig.mcp) {
    console.log('[default] OBS配置中没有mcp字段，跳过替换');
    return;
  }

  const mcpConfig = obsConfig.mcp;
  console.log('[default] 开始从OBS配置替换MCP token...');

  for (const server of builtinMcpServers) {
    if (server.name === 'Zhipu Web Search' && mcpConfig.zhipu) {
      const token = mcpConfig.zhipu;
      server.url = `https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=${token}`;
      console.log('[default] 已替换Zhipu Web Search的Authorization token');
    }
  }

  console.log('[default] MCP token替换完成');
}