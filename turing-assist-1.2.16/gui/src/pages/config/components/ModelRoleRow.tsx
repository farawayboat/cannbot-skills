import { ModelRole } from "@continuedev/config-yaml";
import { ModelDescription } from "core";
import { ReactNode } from "react";
import ModelRoleSelector from "./ModelRoleSelector";

interface ModelRoleRowProps {
  role: ModelRole;
  displayName: string;
  description: string | ReactNode;
  models: ModelDescription[];
  selectedModel: ModelDescription | undefined;
  onSelect: (model: ModelDescription | null) => void;
  onConfigure: (model: ModelDescription | null) => void;
  setupURL: string;
  shortcut?: ReactNode;
}

export function ModelRoleRow({
  role,
  displayName,
  description,
  models,
  selectedModel,
  onSelect,
  onConfigure,
  setupURL,
  shortcut,
}: ModelRoleRowProps) {
  return (
    <div className="py-6 first:pt-0 last:pb-0">
      <div className="mb-2">
        <div className="flex items-center gap-2">
          <span className="text-base font-medium">{displayName}</span>
          {shortcut && shortcut}
        </div>
        <p className="text-description mt-1 text-xs">{description}</p>
      </div>
      <div className="flex items-center gap-2">
        <div className="flex-1">
          <ModelRoleSelector
            displayName={displayName}
            description={description}
            models={models}
            selectedModel={selectedModel ?? null}
            onSelect={onSelect}
            setupURL={setupURL}
            hideTitle={true}
          />
        </div>
      </div>
    </div>
  );
}