import { Tooltip as TooltipPrimitive } from "@base-ui/react/tooltip"
import React from "react"

import { cn } from "../../shared/utils/cn"

function TooltipProvider({ delay = 0, ...props }: TooltipPrimitive.Provider.Props) {
	return <TooltipPrimitive.Provider data-slot="tooltip-provider" delay={delay} {...props} />
}

/**
 * Class-based error boundary for React 18 compatibility.
 * React.ErrorBoundary was introduced in React 19 — using it
 * on React 18 produces a minified #130 error (element type undefined).
 */
class TooltipErrorBoundary extends React.Component<
	{ fallback: React.ReactNode; children: React.ReactNode },
	{ hasError: boolean }
> {
	state = { hasError: false }
	static getDerivedStateFromError() {
		return { hasError: true }
	}
	render() {
		return this.state.hasError ? this.props.fallback : this.props.children
	}
}

/**
 * Extract only the visible trigger content from a tooltip's children,
 * so the error boundary fallback renders the UI element without any
 * tooltip machinery that requires context (which would re-throw
 * Base UI errors #72/#82).
 */
/**
 * Extract only the visible trigger content from a tooltip's children,
 * so the error boundary fallback renders the UI element without any
 * tooltip machinery that requires context (which would re-throw
 * Base UI errors #72/#82).
 */
function extractTriggerContent(children: React.ReactNode): React.ReactNode {
	const arr = React.Children.toArray(children)
	for (const child of arr) {
		if (React.isValidElement(child) && child.type === TooltipTrigger) {
			return child.props.children
		}
	}
	return children
}

/**
 * Safe Tooltip wrapper — catches the floating-ui addEventListener error
 * ("parameter 2 is not of type 'Object'") that occurs in @base-ui/react v1.2.0
 * when the trigger element transitions during render. Instead of crashing the
 * entire ChatView error boundary, we render only the trigger's visible content.
 *
 * IMPORTANT: The fallback must NOT include TooltipTrigger or TooltipContent,
 * because those require TooltipRoot context. Rendering them outside Root
 * re-throws Base UI errors #72 (Portal) and #82 (Trigger).
 *
 * See also: plan/fix-progress-3.md for root-cause analysis.
 */
function SafeTooltip({ children, ...props }: TooltipPrimitive.Root.Props) {
	// When children is a render function, invoke it to get actual elements,
	// then extract trigger content. Use null as payload since we only need
	// the trigger element for fallback display.
	const fallbackContent = typeof children === "function"
		? extractTriggerContent(children(null as unknown as Parameters<typeof children>[0]))
		: extractTriggerContent(children)
	return (
		<TooltipErrorBoundary fallback={fallbackContent}>
			<TooltipPrimitive.Root data-slot="tooltip" {...props}>
				{children}
			</TooltipPrimitive.Root>
		</TooltipErrorBoundary>
	)
}

function Tooltip({ ...props }: TooltipPrimitive.Root.Props) {
	return <SafeTooltip data-slot="tooltip" {...props} />
}

function TooltipTrigger({ ...props }: TooltipPrimitive.Trigger.Props) {
	return <TooltipPrimitive.Trigger data-slot="tooltip-trigger" {...props} />
}

function TooltipContent({
	className,
	side = "top",
	sideOffset = 4,
	align = "center",
	alignOffset = 0,
	children,
	...props
}: TooltipPrimitive.Popup.Props &
	Pick<TooltipPrimitive.Positioner.Props, "align" | "alignOffset" | "side" | "sideOffset">) {
	return (
		<TooltipPrimitive.Portal>
			<TooltipPrimitive.Positioner
				align={align}
				alignOffset={alignOffset}
				side={side}
				sideOffset={sideOffset}
				className="isolate z-50"
			>
				<TooltipPrimitive.Popup
					data-slot="tooltip-content"
					className={cn(
						"data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95 data-[state=delayed-open]:animate-in data-[state=delayed-open]:fade-in-0 data-[state=delayed-open]:zoom-in-95 data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2 rounded-md px-3 py-1.5 text-xs data-[side=inline-start]:slide-in-from-right-2 data-[side=inline-end]:slide-in-from-left-2 bg-foreground text-background z-50 w-fit max-w-xs origin-(--transform-origin)",
						className,
					)}
					{...props}
				>
					{children}
					<TooltipPrimitive.Arrow className="size-2.5 translate-y-[calc(-50%-2px)] rotate-45 rounded-[2px] data-[side=inline-end]:top-1/2! data-[side=inline-end]:-left-1 data-[side=inline-end]:-translate-y-1/2 data-[side=inline-start]:top-1/2! data-[side=inline-start]:-right-1 data-[side=inline-start]:-translate-y-1/2 bg-foreground fill-foreground z-50 data-[side=bottom]:top-1 data-[side=left]:top-1/2! data-[side=left]:-right-1 data-[side=left]:-translate-y-1/2 data-[side=right]:top-1/2! data-[side=right]:-left-1 data-[side=right]:-translate-y-1/2 data-[side=top]:-bottom-2.5" />
				</TooltipPrimitive.Popup>
			</TooltipPrimitive.Positioner>
		</TooltipPrimitive.Portal>
	)
}

export { Tooltip, TooltipTrigger, TooltipContent, TooltipProvider }
