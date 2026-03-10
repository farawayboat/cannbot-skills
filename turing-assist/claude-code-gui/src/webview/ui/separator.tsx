/**
 * Separator Component
 *
 * 基于 @base-ui/react/separator 的分隔符组件
 * 用于在工具栏中分隔不同的选择器
 *
 * @module ui/separator
 */

import * as React from "react";
import { Separator as BaseSeparator } from "@base-ui/react/separator";
import { cn } from "../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export interface SeparatorProps extends React.ComponentPropsWithoutRef<typeof BaseSeparator> {
    /** 分隔方向 */
    orientation?: "horizontal" | "vertical";
    /** 自定义类名 */
    className?: string;
}

// ============================================================================
// Component
// ============================================================================

export const Separator = React.forwardRef<HTMLDivElement, SeparatorProps>(
    ({ className, orientation = "horizontal", ...props }, ref) => {
        return (
            <BaseSeparator
                ref={ref}
                orientation={orientation}
                className={cn(
                    "shrink-0 bg-border",
                    orientation === "horizontal" ? "h-[1px] w-full" : "h-full w-[1px]",
                    className,
                )}
                {...props}
            />
        );
    },
);

Separator.displayName = "Separator";

export default Separator;
