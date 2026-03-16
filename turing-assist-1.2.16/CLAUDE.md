# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# CANN-ASSIST - AI Development Assistant for Huawei CANN Framework

## Project Overview

CANN-ASSIST is a VS Code extension that provides an AI-powered development assistant specifically designed for Huawei's CANN (Compute Architecture for Neural Networks) ecosystem. It integrates AI capabilities for code generation, editing, autocompletion, code review, and documentation generation tailored for CANN development workflows.

## Architecture

### Main Components

- **Core Engine** (`core/`) - Contains the core logic for the AI assistant including autocomplete, command handling, context management, configuration, and LLM integration
- **VS Code Extension** (`extensions/vscode/`) - VS Code extension backend providing the UI and integration layer
- **GUI Interface** (`gui/`) - Web-based graphical user interface for the assistant
- **Binary Tools** (`binary/`) - Compiled binary utilities supporting the assistant functionality
- **CLAUDE GUI** (`claude-code-gui/`) - Enhanced Claude Code GUI integration

### Key Modules

- **Autocomplete** (`core/autocomplete`) - Tab-autocompletion feature with support for CANN-specific models
- **Configuration** (`core/config`) - Management of model configurations, API keys, and settings
- **Context Providers** (`core/context`) - Context extraction and management for AI operations
- **Commands** (`core/commands`) - Implementation of slash commands like `/review`, `/share`, `/cmd`, `/commit`
- **Code Review** (`extensions/vscode/src/codeReview`) - Automated code review capabilities
- **Documentation Generation** (`core/canndoc`) - CANN-specific documentation generation

## Development Commands

### Prerequisites
```bash
Node.js >= 20.11.0
VS Code >= 1.70.0
```

### Setup
```bash
cd turing-assist
npm install
# Install dependencies in subdirectories
cd core && npm install && cd ..
cd gui && npm install && cd ..
cd extensions/vscode && npm install && cd ../..
```

### Building
```bash
npm run tsc:watch              # Watch mode for all components simultaneously
npm run tsc:watch:gui          # Watch GUI only
npm run tsc:watch:vscode       # Watch VS Code extension only
npm run tsc:watch:core         # Watch core module only
npm run tsc:watch:binary       # Watch binary tools only

# Package extension
cd extensions/vscode
npm run package                 # Create .vsix extension package
```

### Running in Development Mode
1. Open the project in VS Code
2. Press `Ctrl+Shift+P` (or `Cmd+Shift+P` on macOS)
3. Select `Tasks: Run Task`
4. Choose `install-all-dependencies`
5. Go to the `Run and Debug` panel
6. Select `Launch Extension` and click the start button

### Key Configuration
- Models: DeepSeek-R1, DeepSeek-V3, seed-coder-8b, aixcoder_7b_base
- Default port: Various AI model APIs (DeepSeek, Qwen, GLM-5)
- API Keys: Configured in config.json with encrypted storage

## Key Features

### CANN-Specific AI Assistance
- **Ascend Operator Support** - Assistance with Ascend operator development
- **Code Review** - Automated CANN-specific code review with `/review` command
- **Documentation Generation** - AI-powered documentation generation using Qwen models
- **UT Workflow** - Unit test generation workflow for CANN code

### AI Capabilities
- **Chat** - Interactive AI chat interface for development assistance
- **Autocomplete** - Real-time code suggestions as you type (tab-based)
- **Edit** - Natural language code modification
- **Actions** - Predefined shortcuts for common CANN development tasks

### Model Configuration
The system supports multiple AI models with different providers:
- **Chat Models**: DeepSeek, Qwen series, GLM-5
- **Autocomplete Models**: Seed-Coder-8B, AIXCoder-7B-Base
- **Code Review Model**: DeepSeek Reasoner
- **Documentation Model**: Qwen Flash

## Project Structure

```
turing-assist/
├── claude-code-gui/            # Claude Code GUI implementation
├── core/                       # Core AI assistant functionality
│   ├── autocomplete/           # Tab-autocompletion engine
│   ├── canndoc/                # CANN documentation generator
│   ├── commands/               # Slash command implementations
│   ├── config/                 # Configuration management
│   ├── context/                # Context extraction and management
│   ├── continueServer/         # Continuation server
│   ├── llm/                    # LLM integration
│   ├── promptFiles/            # AI prompt templates
│   ├── protocol/               # Communication protocols
│   └── util/                   # Utility functions
├── binary/                     # Binary tools
├── gui/                        # Graphical user interface
└── extensions/vscode/          # VS Code extension
    ├── src/                    # Extension source code
    ├── media/                  # Assets and icons
    └── out/                    # Built extension files
```

## Important Configuration Files

- `config.json` - Main configuration file containing AI model settings, API keys, and workflow configurations
- `extensions/vscode/package.json` - VS Code extension manifest with commands and contributions
- `core/config/default.ts` - Default configuration values and model settings

## Key VS Code Commands

- `OptixChat.ascendOperator` - Work with Ascend operators
- `cann-assist.codeReview` - Execute code review
- `cann-assist.docGenerate` - Generate documentation
- `OptixChat.utWorkflow` - UT task management
- `cann-assist.focusEdit` - Edit code with natural language (Ctrl+I)
- `cann-assist.focusCANNASSISTInput` - Focus CANN-ASSIST input (Ctrl+L)

## Security & API Key Management

The system implements secure storage for API keys:
- Encrypted storage using VS Code's secret storage
- Support for various API key formats (DeepSeek, Alibaba, Zhipu AI)
- Migration system for legacy API key formats
- Automatic decryption and storage of preset model keys

## Development Workflow

1. **Local Development**: Use the debug configuration to launch the extension in development mode
2. **Testing**: The extension supports various test workflows including unit tests and e2e tests
3. **Building**: Use the provided npm scripts to build the extension
4. **Publishing**: The extension can be packaged and published to the VS Code marketplace

## CANN-Specific Functionality

The system includes specialized features for CANN development:
- Integration with Ascend operator development
- CANN-specific code review guidelines
- Optimized prompting for neural network compute architectures
- UT generation tailored for CANN frameworks