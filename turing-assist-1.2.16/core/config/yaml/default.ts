import { AssistantUnrolled } from "@continuedev/config-yaml";

const builtinMcpServers = [
  {
    name: "Sequential Thinking",
    command: "npx",
    args: ["-y", "@modelcontextprotocol/server-sequential-thinking"],
    type: "stdio" as const,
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