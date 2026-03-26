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
    url: "https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=f07362bfc481417bba9302445e314c2f.hSi8s96mQRnreJIf",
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