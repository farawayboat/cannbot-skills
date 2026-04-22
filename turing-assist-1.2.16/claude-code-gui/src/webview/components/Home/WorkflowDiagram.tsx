/**
 * WorkflowDiagram
 *
 * Renders `workflow.steps` as a horizontal left-to-right DAG. Layout is
 * plain CSS flex (columns = topological layers); edges are drawn with a
 * single SVG overlay that measures node positions via refs so the spec's
 * "no d3 / no reactflow" rule holds.
 *
 * Each step becomes a <div.workflow-node>. Node states:
 *   - completed  (if current step > index in a linear run)
 *   - running    (the active step)
 *   - pending    (default)
 *
 * Optional steps render with a dashed border; steps with maxIterations > 1
 * get a small "×N" chip in the top-right corner.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Circle } from "lucide-react";
import type { WorkflowStep } from "../../../shared/types/marketplace";
import "./team-detail.css";

export interface WorkflowDiagramProps {
    steps: WorkflowStep[];
    /** 1-based index of the running step; 0 or undefined = none. */
    runningStep?: number;
    /** 1-based index of completed steps (everything before this is done). */
    completedUpTo?: number;
}

/** Linearised layers via Kahn's algorithm; steps without deps land in layer 0. */
function layerize(steps: WorkflowStep[]): WorkflowStep[][] {
    const layerOf = new Map<string, number>();
    const byId = new Map(steps.map((s) => [s.id, s]));

    // Compute each node's layer = max(layer of deps) + 1 (or 0 if no deps).
    // Cycles are not expected; if a dep can't be resolved we treat it as layer 0.
    const compute = (id: string, visiting: Set<string>): number => {
        if (layerOf.has(id)) return layerOf.get(id)!;
        if (visiting.has(id)) return 0;
        const step = byId.get(id);
        if (!step) return 0;
        visiting.add(id);
        const deps = step.after || [];
        const depth =
            deps.length === 0
                ? 0
                : Math.max(...deps.map((d) => compute(d, visiting) + 1));
        visiting.delete(id);
        layerOf.set(id, depth);
        return depth;
    };
    steps.forEach((s) => compute(s.id, new Set()));

    const layers: WorkflowStep[][] = [];
    steps.forEach((s) => {
        const l = layerOf.get(s.id) ?? 0;
        if (!layers[l]) layers[l] = [];
        layers[l].push(s);
    });
    // Ensure all layers are arrays (in case compute skipped something).
    return layers.filter(Boolean);
}

interface EdgeSpec {
    from: string;
    to: string;
    completed: boolean;
}

export const WorkflowDiagram: React.FC<WorkflowDiagramProps> = ({
    steps,
    runningStep,
    completedUpTo,
}) => {
    const containerRef = useRef<HTMLDivElement>(null);
    const nodeRefs = useRef<Map<string, HTMLDivElement>>(new Map());
    const [edges, setEdges] = useState<
        Array<EdgeSpec & { x1: number; y1: number; x2: number; y2: number }>
    >([]);

    const layers = useMemo(() => layerize(steps), [steps]);

    const stepStateById = useMemo(() => {
        const map = new Map<string, "pending" | "running" | "completed">();
        const completed = completedUpTo ?? 0;
        const running = runningStep ?? 0;
        steps.forEach((s, i) => {
            const oneBased = i + 1;
            if (oneBased < completed || oneBased <= completed) {
                map.set(s.id, oneBased <= completed ? "completed" : "pending");
            } else if (oneBased === running) {
                map.set(s.id, "running");
            } else {
                map.set(s.id, "pending");
            }
        });
        return map;
    }, [steps, runningStep, completedUpTo]);

    const edgeSpecs = useMemo<EdgeSpec[]>(() => {
        const list: EdgeSpec[] = [];
        steps.forEach((s) => {
            (s.after || []).forEach((from) => {
                list.push({
                    from,
                    to: s.id,
                    completed:
                        stepStateById.get(from) === "completed" &&
                        (stepStateById.get(s.id) === "completed" ||
                            stepStateById.get(s.id) === "running"),
                });
            });
        });
        return list;
    }, [steps, stepStateById]);

    const measureEdges = useCallback(() => {
        const container = containerRef.current;
        if (!container) return;
        const containerRect = container.getBoundingClientRect();

        const measured = edgeSpecs
            .map((edge) => {
                const fromNode = nodeRefs.current.get(edge.from);
                const toNode = nodeRefs.current.get(edge.to);
                if (!fromNode || !toNode) return null;
                const fromRect = fromNode.getBoundingClientRect();
                const toRect = toNode.getBoundingClientRect();
                return {
                    ...edge,
                    x1: fromRect.right - containerRect.left,
                    y1: fromRect.top + fromRect.height / 2 - containerRect.top,
                    x2: toRect.left - containerRect.left,
                    y2: toRect.top + toRect.height / 2 - containerRect.top,
                };
            })
            .filter(Boolean) as Array<
            EdgeSpec & { x1: number; y1: number; x2: number; y2: number }
        >;
        setEdges(measured);
    }, [edgeSpecs]);

    useEffect(() => {
        measureEdges();
        // Re-measure when the layout changes (resize / font load / scroll parent width change).
        const container = containerRef.current;
        if (!container || typeof ResizeObserver === "undefined") return;
        const ro = new ResizeObserver(() => measureEdges());
        ro.observe(container);
        nodeRefs.current.forEach((n) => ro.observe(n));
        window.addEventListener("resize", measureEdges);
        return () => {
            ro.disconnect();
            window.removeEventListener("resize", measureEdges);
        };
    }, [measureEdges, layers]);

    if (!steps || steps.length === 0) {
        return (
            <div className="workflow-diagram__empty">
                📋 该 Team 未声明工作流，查看 AGENTS.md 了解详情
            </div>
        );
    }

    return (
        <div className="workflow-diagram">
            <div className="workflow-diagram__scroll">
                <div className="workflow-diagram__positions" ref={containerRef}>
                    {layers.map((layer, layerIndex) => (
                        <div key={layerIndex} className="workflow-diagram__column">
                            {layer.map((step) => {
                                const state = stepStateById.get(step.id) || "pending";
                                const optional = step.optional === true;
                                const iterations = step.maxIterations;
                                const showIter =
                                    typeof iterations === "number" && iterations > 1;
                                return (
                                    <div
                                        key={step.id}
                                        ref={(el) => {
                                            if (el) nodeRefs.current.set(step.id, el);
                                            else nodeRefs.current.delete(step.id);
                                        }}
                                        className="workflow-node"
                                        data-state={state}
                                        data-optional={optional ? "true" : "false"}
                                        title={
                                            step.description ||
                                            (step.agent
                                                ? `执行：${step.agent}`
                                                : step.name)
                                        }
                                    >
                                        <span className="workflow-node__title">
                                            {step.name}
                                        </span>
                                        {step.agent && (
                                            <span
                                                className="workflow-node__agent"
                                                title={step.agent}
                                            >
                                                🤖 {step.agent}
                                            </span>
                                        )}
                                        {showIter && (
                                            <span
                                                className="workflow-node__iter"
                                                aria-label={`最多 ${iterations} 轮`}
                                            >
                                                ×{iterations}
                                            </span>
                                        )}
                                        <span
                                            className="workflow-node__marker"
                                            aria-hidden="true"
                                        >
                                            {state === "completed" ? (
                                                <Check size={12} />
                                            ) : state === "running" ? (
                                                "◉"
                                            ) : (
                                                <Circle size={10} />
                                            )}
                                        </span>
                                    </div>
                                );
                            })}
                        </div>
                    ))}
                    <svg className="workflow-diagram__svg" aria-hidden="true">
                        <defs>
                            <marker
                                id="wf-arrow"
                                markerWidth="8"
                                markerHeight="8"
                                refX="7"
                                refY="4"
                                orient="auto"
                            >
                                <path
                                    d="M 0 0 L 8 4 L 0 8 Z"
                                    className="workflow-diagram__arrowhead-fill"
                                />
                            </marker>
                            <marker
                                id="wf-arrow-accent"
                                markerWidth="8"
                                markerHeight="8"
                                refX="7"
                                refY="4"
                                orient="auto"
                            >
                                <path
                                    d="M 0 0 L 8 4 L 0 8 Z"
                                    className="workflow-diagram__arrowhead-fill--accent"
                                />
                            </marker>
                        </defs>
                        {edges.map((edge, i) => {
                            // Cubic bezier with horizontal tangents for a tidy S-curve.
                            const midX = (edge.x1 + edge.x2) / 2;
                            const d = `M ${edge.x1} ${edge.y1} C ${midX} ${edge.y1}, ${midX} ${edge.y2}, ${edge.x2 - 6} ${edge.y2}`;
                            return (
                                <path
                                    key={i}
                                    d={d}
                                    className="workflow-diagram__edge"
                                    data-completed={edge.completed}
                                    markerEnd={
                                        edge.completed
                                            ? "url(#wf-arrow-accent)"
                                            : "url(#wf-arrow)"
                                    }
                                />
                            );
                        })}
                    </svg>
                </div>
            </div>
        </div>
    );
};

export default WorkflowDiagram;
