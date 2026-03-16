import React, { useState } from "react";
import { Modal } from "./Modal";
import { ServersTab, type MCPServer } from "./ServersTab";
import { SkillsTab } from "./SkillsTab";

// Re-export types for backward compatibility
export type { MCPServer, MCPServerType, PopularServer } from "./ServersTab";

export interface MCPModalProps {
    isOpen: boolean;
    onClose: () => void;
    servers?: MCPServer[];
    onToggleServer?: (id: string, enabled: boolean) => void;
    onDeleteServer?: (id: string) => void;
    onAddServer?: (server: Omit<MCPServer, "id">) => void;
    initialTab?: "servers" | "skills";
}


type TabType = "skills" | "servers";

export const MCPModal: React.FC<MCPModalProps> = ({
    isOpen,
    onClose,
    servers = [],
    onToggleServer = () => {},
    onDeleteServer = () => {},
    onAddServer = () => {},
    initialTab = "skills",
}) => {
    const [activeTab, setActiveTab] = useState<TabType>(initialTab);

    return (
        <Modal isOpen={isOpen} onClose={onClose} title="工具" width="lg">
            {/* Tab Navigation */}
            <div className="flex gap-1 mb-4 border-b border-white/10">
                <button
                    onClick={() => setActiveTab("skills")}
                    className={`
                        px-3 py-2 text-xs font-medium transition-all relative
                        ${activeTab === "skills"
                            ? "text-white/90"
                            : "text-white/40 hover:text-white/60"
                        }
                    `}
                >
                    Skills
                    {activeTab === "skills" && (
                        <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-blue-500/80 rounded-t" />
                    )}
                </button>
                <button
                    onClick={() => setActiveTab("servers")}
                    className={`
                        px-3 py-2 text-xs font-medium transition-all relative
                        ${activeTab === "servers"
                            ? "text-white/90"
                            : "text-white/40 hover:text-white/60"
                        }
                    `}
                >
                    MCP
                    {activeTab === "servers" && (
                        <div className="absolute bottom-0 left-0 right-0 h-0.5 bg-blue-500/80 rounded-t" />
                    )}
                </button>
            </div>

            {/* Tab Content */}
            {activeTab === "skills" ? (
                <SkillsTab />
            ) : (
                <ServersTab
                    servers={servers}
                    onToggleServer={onToggleServer}
                    onDeleteServer={onDeleteServer}
                    onAddServer={onAddServer}
                />
            )}
        </Modal>
    );
};
