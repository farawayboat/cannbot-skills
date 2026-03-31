import { LumpToolbar } from "./LumpToolbar/LumpToolbar";

interface LumpProps {
  hideConfigButtons?: boolean;
}

/**
 * Simplified toolbar component that only shows the toolbar without expansion
 */
export function Lump({ hideConfigButtons }: LumpProps) {
  return (
    <div
      className="rounded-t-default border-command-border mx-1.5 border-l border-r border-t"
      style={{ backgroundColor: "var(--cannassist-input-bg)" }}
    >
      <div className="xs:px-2 px-1 py-0.5">
        <LumpToolbar hideConfigButtons={hideConfigButtons} />
      </div>
    </div>
  );
}