/**
 * CategoryTabs
 *
 * Horizontal tabs for filtering first-screen content by marketplace category.
 * The first tab is always "全部" (all). Selection is driven by `active` prop;
 * the underline indicator slides via translateX + width transitions so the
 * browser never has to run layout on keyboard/click toggles.
 */

import React, { useEffect, useMemo, useRef, useState } from "react";
import type { CategoryDef } from "../../../shared/types/marketplace";
import "./home.css";

const ALL_TAB_ID = "__all__";
const FALLBACK_EMOJI = "📁";

export interface CategoryTabsProps {
    categories: CategoryDef[];
    active: string;
    onChange: (categoryId: string) => void;
}

interface IndicatorStyle {
    width: number;
    left: number;
    opacity: number;
}

export const CategoryTabs: React.FC<CategoryTabsProps> = ({ categories, active, onChange }) => {
    const containerRef = useRef<HTMLDivElement>(null);
    const tabsRef = useRef<Map<string, HTMLButtonElement>>(new Map());
    const [indicator, setIndicator] = useState<IndicatorStyle>({ width: 0, left: 0, opacity: 0 });

    const orderedTabs = useMemo(() => {
        const sorted = [...categories].sort((a, b) => a.order - b.order);
        return [{ id: ALL_TAB_ID, name: "全部", icon: "✨", order: -Infinity } as CategoryDef, ...sorted];
    }, [categories]);

    // useEffect (not useLayoutEffect) to prevent setState-in-layout-phase
    // loops. useLayoutEffect → setIndicator triggers a synchronous full-tree
    // re-render; if the parent creates a new `categories` reference on each
    // call (e.g. via `?? []`) orderedTabs gets a new reference every pass,
    // re-firing the effect endlessly → React error #185.
    useEffect(() => {
        const node = tabsRef.current.get(active);
        const container = containerRef.current;
        if (!node || !container) {
            setIndicator((prev) => ({ ...prev, opacity: 0 }));
            return;
        }
        const containerRect = container.getBoundingClientRect();
        const rect = node.getBoundingClientRect();
        setIndicator({
            width: rect.width,
            left: rect.left - containerRect.left + container.scrollLeft,
            opacity: 1,
        });
    }, [active, orderedTabs]);

    // Re-measure on container resize (sidebar drag, window resize, etc.).
    useEffect(() => {
        const container = containerRef.current;
        if (!container || typeof ResizeObserver === "undefined") {
            return;
        }
        const observer = new ResizeObserver(() => {
            const node = tabsRef.current.get(active);
            if (!node) return;
            const containerRect = container.getBoundingClientRect();
            const rect = node.getBoundingClientRect();
            setIndicator({
                width: rect.width,
                left: rect.left - containerRect.left + container.scrollLeft,
                opacity: 1,
            });
        });
        observer.observe(container);
        return () => observer.disconnect();
    }, [active]);

    const handleKeyDown = (
        event: React.KeyboardEvent<HTMLButtonElement>,
        currentIndex: number,
    ) => {
        if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") {
            return;
        }
        event.preventDefault();
        const next =
            event.key === "ArrowRight"
                ? (currentIndex + 1) % orderedTabs.length
                : (currentIndex - 1 + orderedTabs.length) % orderedTabs.length;
        const targetTab = orderedTabs[next];
        onChange(targetTab.id);
        tabsRef.current.get(targetTab.id)?.focus();
    };

    return (
        <div
            ref={containerRef}
            className="category-tabs"
            role="tablist"
            aria-label="能力分类筛选"
        >
            {orderedTabs.map((tab, index) => {
                const isActive = tab.id === active;
                const emoji = tab.icon && tab.icon.length <= 4 ? tab.icon : FALLBACK_EMOJI;
                return (
                    <button
                        key={tab.id}
                        ref={(el) => {
                            if (el) {
                                tabsRef.current.set(tab.id, el);
                            } else {
                                tabsRef.current.delete(tab.id);
                            }
                        }}
                        type="button"
                        role="tab"
                        aria-selected={isActive}
                        tabIndex={isActive ? 0 : -1}
                        data-active={isActive}
                        className="category-tab"
                        onClick={() => onChange(tab.id)}
                        onKeyDown={(e) => handleKeyDown(e, index)}
                    >
                        <span className="category-tab__emoji" aria-hidden="true">
                            {emoji}
                        </span>
                        <span>{tab.name}</span>
                    </button>
                );
            })}
            <span
                className="category-tabs__indicator"
                aria-hidden="true"
                style={{
                    width: indicator.width,
                    transform: `translateX(${indicator.left}px)`,
                    opacity: indicator.opacity,
                }}
            />
        </div>
    );
};

export const ALL_CATEGORY_ID = ALL_TAB_ID;

export default CategoryTabs;
