/**
 * Searchable List Popover Component
 *
 * A popover with search functionality for selecting items from a list
 *
 * @module webview/ui/searchable-list-popover
 */

import { Popover as PopoverPrimitive } from "@base-ui/react/popover"
import { cn } from "../../shared/utils/cn"
import {
    createContext,
    type ReactNode,
    useCallback,
    useContext,
    useEffect,
    useRef,
    useState,
} from "react"
import { ScrollArea } from "./scroll-area"

// ============================================================================
// Context
// ============================================================================

interface SearchableListPopoverContextValue {
    open: boolean
    setOpen: (open: boolean) => void
    search: string
    setSearch: (search: string) => void
}

const SearchableListPopoverContext = createContext<SearchableListPopoverContextValue | null>(null)

function useSearchableListPopover() {
    const ctx = useContext(SearchableListPopoverContext)
    if (!ctx) throw new Error("SearchableListPopover.* must be used within <SearchableListPopover>")
    return ctx
}

// ============================================================================
// Root
// ============================================================================

interface SearchableListPopoverProps {
    children: ReactNode
    open?: boolean
    onOpenChange?: (open: boolean) => void
}

function SearchableListPopover({
    children,
    open: controlledOpen,
    onOpenChange,
}: SearchableListPopoverProps) {
    const [internalOpen, setInternalOpen] = useState(false)
    const open = controlledOpen ?? internalOpen

    const setOpen = useCallback(
        (next: boolean) => {
            if (controlledOpen === undefined) setInternalOpen(next)
            onOpenChange?.(next)
        },
        [controlledOpen, onOpenChange],
    )

    const [search, setSearch] = useState("")

    // Reset search when popover closes
    useEffect(() => {
        if (!open) setSearch("")
    }, [open])

    return (
        <SearchableListPopoverContext.Provider value={{ open, setOpen, search, setSearch }}>
            <PopoverPrimitive.Root open={open} onOpenChange={setOpen}>
                {children}
            </PopoverPrimitive.Root>
        </SearchableListPopoverContext.Provider>
    )
}

// ============================================================================
// Trigger
// ============================================================================

function SearchableListPopoverTrigger({ className, ...props }: PopoverPrimitive.Trigger.Props) {
    return (
        <PopoverPrimitive.Trigger
            data-slot="searchable-list-popover-trigger"
            className={className}
            {...props}
        />
    )
}

// ============================================================================
// Content
// ============================================================================

interface SearchableListPopoverContentProps extends PopoverPrimitive.Popup.Props {
    /** Width class, defaults to "w-72" */
    width?: string
    align?: PopoverPrimitive.Positioner.Props["align"]
    side?: PopoverPrimitive.Positioner.Props["side"]
    sideOffset?: PopoverPrimitive.Positioner.Props["sideOffset"]
}

function SearchableListPopoverContent({
    children,
    className,
    width = "w-72",
    align = "end",
    side = "top",
    sideOffset = 4,
    ...props
}: SearchableListPopoverContentProps) {
    return (
        <PopoverPrimitive.Portal>
            <PopoverPrimitive.Positioner
                align={align}
                side={side}
                sideOffset={sideOffset}
                className="isolate z-50"
            >
                <PopoverPrimitive.Popup
                    data-slot="searchable-list-popover-content"
                    className={cn(
                        "bg-popover text-popover-foreground data-open:animate-in data-closed:animate-out data-closed:fade-out-0 data-open:fade-in-0 data-closed:zoom-out-95 data-open:zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2 ring-foreground/10 z-50 origin-(--transform-origin) overflow-hidden rounded-md shadow-md ring-1 outline-hidden",
                        width,
                        className,
                    )}
                    {...props}
                >
                    {children}
                </PopoverPrimitive.Popup>
            </PopoverPrimitive.Positioner>
        </PopoverPrimitive.Portal>
    )
}

// ============================================================================
// Search
// ============================================================================

interface SearchableListPopoverSearchProps {
    placeholder?: string
    icon?: ReactNode
    className?: string
}

function SearchableListPopoverSearch({
    placeholder = "Search...",
    icon,
    className,
}: SearchableListPopoverSearchProps) {
    const { open, search, setSearch } = useSearchableListPopover()
    const inputRef = useRef<HTMLInputElement>(null)

    useEffect(() => {
        if (open) {
            const timer = setTimeout(() => inputRef.current?.focus(), 0)
            return () => clearTimeout(timer)
        }
    }, [open])

    return (
        <div className={cn("flex items-center gap-2 border-b bg-muted/30 px-2 py-1.5", className)}>
            {icon && <span className="shrink-0 text-muted-foreground">{icon}</span>}
            <input
                ref={inputRef}
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={placeholder}
                className="h-6 w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground/50 focus:outline-none"
            />
        </div>
    )
}

// ============================================================================
// List
// ============================================================================

interface SearchableListPopoverListProps {
    children: ReactNode
    className?: string
    /** Max height class, defaults to "max-h-64" */
    maxHeight?: string
}

function SearchableListPopoverList({
    children,
    className,
    maxHeight = "max-h-64",
}: SearchableListPopoverListProps) {
    return (
        <ScrollArea
            className={cn(
                "overflow-hidden [&>[data-slot=scroll-area-viewport]]:max-h-[inherit]",
                maxHeight,
                className,
            )}
        >
            {children}
        </ScrollArea>
    )
}

// ============================================================================
// Group
// ============================================================================

interface SearchableListPopoverGroupProps {
    label: React.ReactNode
    children: ReactNode
    className?: string
    /** 是否显示顶部分割线 */
    showDivider?: boolean
}

function SearchableListPopoverGroup({
    label,
    children,
    className,
    showDivider = false,
}: SearchableListPopoverGroupProps) {
    return (
        <div className={cn("scroll-my-1", showDivider && "border-t", className)}>
            {/* Provider 标题行 - 深色背景 */}
            <div className="bg-muted/50 text-muted-foreground flex items-center gap-2 border-b px-2 py-1.5 text-xs font-medium">
                {label}
            </div>
            {/* 模型列表区域 - 浅色背景 */}
            <div className="p-1">
                {children}
            </div>
        </div>
    )
}

// ============================================================================
// Item
// ============================================================================

interface SearchableListPopoverItemProps {
    children: ReactNode
    onSelect: () => void
    isActive?: boolean
    className?: string
}

function SearchableListPopoverItem({
    children,
    onSelect,
    isActive,
    className,
}: SearchableListPopoverItemProps) {
    return (
        <button
            type="button"
            onClick={onSelect}
            className={cn(
                "hover:bg-accent hover:text-accent-foreground focus:bg-accent focus:text-accent-foreground gap-2 rounded-sm py-1.5 pr-8 pl-2 text-sm relative flex w-full cursor-default items-center text-left outline-hidden select-none transition-colors",
                isActive && "bg-accent text-accent-foreground",
                className,
            )}
        >
            {children}
        </button>
    )
}

// ============================================================================
// Empty
// ============================================================================

interface SearchableListPopoverEmptyProps {
    children?: ReactNode
    className?: string
}

function SearchableListPopoverEmpty({ children, className }: SearchableListPopoverEmptyProps) {
    return (
        <div className={cn("py-4 text-center text-sm text-muted-foreground", className)}>
            {children ?? "No results found"}
        </div>
    )
}

// ============================================================================
// Hook
// ============================================================================

function useSearchableListPopoverSearch() {
    const { search } = useSearchableListPopover()
    return search
}

// ============================================================================
// Exports
// ============================================================================

export {
    SearchableListPopover,
    SearchableListPopoverTrigger,
    SearchableListPopoverContent,
    SearchableListPopoverSearch,
    SearchableListPopoverList,
    SearchableListPopoverGroup,
    SearchableListPopoverItem,
    SearchableListPopoverEmpty,
    useSearchableListPopoverSearch,
}
