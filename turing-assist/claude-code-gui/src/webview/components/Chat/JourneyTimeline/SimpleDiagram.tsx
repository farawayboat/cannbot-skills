/**
 * SimpleDiagram Component
 *
 * Lightweight SVG-based diagram renderer for sequence diagrams and flowcharts.
 * Zero dependencies, compatible with VSCode webview.
 *
 * @module components/Chat/JourneyTimeline/SimpleDiagram
 */

import React from "react";

interface SimpleDiagramProps {
    chart: string;
    className?: string;
}

/**
 * Parse sequence diagram text
 * Example:
 * sequenceDiagram
 *     participant A as Alice
 *     participant B as Bob
 *     A->>B: Hello
 *     B-->>A: Hi
 */
const parseSequenceDiagram = (chart: string) => {
    const lines = chart.trim().split("\n");
    const participants: { id: string; label: string }[] = [];
    const messages: { from: string; to: string; text: string; type: string }[] = [];

    for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith("sequenceDiagram")) continue;

        // Parse participant definition: participant A as Alice
        const participantMatch = trimmed.match(/^participant\s+(\w+)\s+as\s+(.+)$/i);
        if (participantMatch) {
            participants.push({ id: participantMatch[1], label: participantMatch[2] });
            continue;
        }

        // Parse participant shorthand: participant Alice
        const simpleParticipantMatch = trimmed.match(/^participant\s+(\w+)$/i);
        if (simpleParticipantMatch) {
            const id = simpleParticipantMatch[1];
            participants.push({ id, label: id });
            continue;
        }

        // Parse message: A->>B: Hello
        // Types: ->> (solid arrow), -->> (dashed arrow), -> (solid line), -- (dashed line)
        const messageMatch = trimmed.match(/^(\w+)(-?)(-?)(>>?)(\w+):\s*(.+)$/);
        if (messageMatch) {
            const from = messageMatch[1];
            const dash1 = messageMatch[2];
            const dash2 = messageMatch[3];
            const arrow = messageMatch[4];
            const to = messageMatch[5];
            const text = messageMatch[6];

            // Determine message type
            let type = "solid";
            if (dash1 === "-" && dash2 === "-") type = "dashed";

            messages.push({ from, to, text, type });

            // Auto-add participants if not defined
            if (!participants.find((p) => p.id === from)) {
                participants.push({ id: from, label: from });
            }
            if (!participants.find((p) => p.id === to)) {
                participants.push({ id: to, label: to });
            }
        }
    }

    return { participants, messages };
};

/**
 * Parse flowchart text
 * Example:
 * flowchart TD
 *     A[Start] --> B{Decision}
 *     B -->|Yes| C[End]
 *     B -->|No| D[Retry]
 */
const parseFlowchart = (chart: string) => {
    const lines = chart.trim().split("\n");
    const nodes: { id: string; label: string; type: string }[] = [];
    const edges: { from: string; to: string; label?: string }[] = [];

    for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.match(/^flowchart\s+(TD|LR|RL|BT)/i)) continue;

        // Parse node definition with edge: A[Start] --> B{Decision}
        // or A --> B
        const edgeMatch = trimmed.match(
            /^(.+?)\s*(-?-?\s*\|?([^|]*)\|?\s*->\s*-?-?)\s*(.+?)$/
        );

        if (edgeMatch) {
            const fromPart = edgeMatch[1].trim();
            const edgeLabel = edgeMatch[3]?.trim();
            const toPart = edgeMatch[4].trim();

            // Extract node ID and label from parts like "A[Start]" or "A{Decision}"
            const parseNode = (part: string) => {
                const match = part.match(/^(\w+)\s*[[{\(]([^\]})]+)[\]})]$/);
                if (match) {
                    return { id: match[1], label: match[2], type: getNodeType(part) };
                }
                return { id: part, label: part, type: "rect" };
            };

            const fromNode = parseNode(fromPart);
            const toNode = parseNode(toPart);

            // Add nodes if not exists
            if (!nodes.find((n) => n.id === fromNode.id)) {
                nodes.push(fromNode);
            }
            if (!nodes.find((n) => n.id === toNode.id)) {
                nodes.push(toNode);
            }

            edges.push({
                from: fromNode.id,
                to: toNode.id,
                label: edgeLabel || undefined,
            });
        }
    }

    return { nodes, edges };
};

const getNodeType = (part: string): string => {
    if (part.includes("[")) return "rect";
    if (part.includes("{")) return "diamond";
    if (part.includes("(")) return "circle";
    return "rect";
};

/**
 * Render sequence diagram as SVG
 */
const SequenceDiagram: React.FC<{ participants: any[]; messages: any[] }> = ({
    participants,
    messages,
}) => {
    const participantWidth = 120;
    const participantHeight = 40;
    const verticalSpacing = 60;
    const marginX = 60;
    const marginY = 40;

    const width = Math.max(
        participants.length * participantWidth + (participants.length + 1) * marginX,
        400
    );
    const height = marginY * 2 + participantHeight + messages.length * verticalSpacing + 40;

    // Calculate participant positions
    const participantX = (index: number) =>
        marginX + index * (participantWidth + marginX) + participantWidth / 2;

    return (
        <svg
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-auto"
        >
            {/* Background */}
            <rect width={width} height={height} fill="transparent" />

            {/* Participant boxes */}
            {participants.map((p, i) => {
                const x = participantX(i) - participantWidth / 2;
                const y = marginY;

                return (
                    <g key={p.id}>
                        {/* Box */}
                        <rect
                            x={x}
                            y={y}
                            width={participantWidth}
                            height={participantHeight}
                            rx={4}
                            fill="#1e293b"
                            stroke="#3b82f6"
                            strokeWidth={1}
                        />
                        {/* Label */}
                        <text
                            x={x + participantWidth / 2}
                            y={y + participantHeight / 2}
                            textAnchor="middle"
                            dominantBaseline="middle"
                            fill="#e2e8f0"
                            fontSize={12}
                            fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                        >
                            {p.label}
                        </text>
                        {/* Lifeline */}
                        <line
                            x1={x + participantWidth / 2}
                            y1={y + participantHeight}
                            x2={x + participantWidth / 2}
                            y2={height - marginY}
                            stroke="#475569"
                            strokeWidth={1}
                            strokeDasharray="4,4"
                        />
                    </g>
                );
            })}

            {/* Messages */}
            {messages.map((msg, i) => {
                const fromIndex = participants.findIndex((p) => p.id === msg.from);
                const toIndex = participants.findIndex((p) => p.id === msg.to);

                if (fromIndex === -1 || toIndex === -1) return null;

                const fromX = participantX(fromIndex);
                const toX = participantX(toIndex);
                const y = marginY + participantHeight + 30 + i * verticalSpacing;

                const isLeftToRight = toIndex > fromIndex;
                const startX = fromX + (isLeftToRight ? 20 : -20);
                const endX = toX + (isLeftToRight ? -20 : 20);

                return (
                    <g key={i}>
                        {/* Arrow line */}
                        <line
                            x1={startX}
                            y1={y}
                            x2={endX}
                            y2={y}
                            stroke="#94a3b8"
                            strokeWidth={1.5}
                            strokeDasharray={msg.type === "dashed" ? "5,5" : undefined}
                            markerEnd="url(#arrowhead)"
                        />
                        {/* Message text */}
                        <text
                            x={(startX + endX) / 2}
                            y={y - 8}
                            textAnchor="middle"
                            fill="#cbd5e1"
                            fontSize={11}
                            fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                        >
                            {msg.text}
                        </text>
                    </g>
                );
            })}

            {/* Arrow marker definition */}
            <defs>
                <marker
                    id="arrowhead"
                    markerWidth="10"
                    markerHeight="7"
                    refX="9"
                    refY="3.5"
                    orient="auto"
                >
                    <polygon points="0 0, 10 3.5, 0 7" fill="#94a3b8" />
                </marker>
            </defs>
        </svg>
    );
};

/**
 * Render flowchart as SVG
 */
const Flowchart: React.FC<{ nodes: any[]; edges: any[] }> = ({ nodes, edges }) => {
    // Simple grid layout
    const nodeWidth = 100;
    const nodeHeight = 40;
    const horizontalSpacing = 150;
    const verticalSpacing = 80;
    const marginX = 50;
    const marginY = 30;

    // Calculate positions (simple top-down layout)
    const nodePositions: Record<string, { x: number; y: number }> = {};

    nodes.forEach((node, index) => {
        const level = Math.floor(index / 3);
        const position = index % 3;
        nodePositions[node.id] = {
            x: marginX + position * horizontalSpacing,
            y: marginY + level * verticalSpacing,
        };
    });

    const width = Math.max(400, marginX * 2 + 3 * horizontalSpacing);
    const height = Math.max(200, marginY * 2 + Math.ceil(nodes.length / 3) * verticalSpacing);

    const renderNode = (node: any) => {
        const pos = nodePositions[node.id];
        if (!pos) return null;

        const x = pos.x;
        const y = pos.y;

        if (node.type === "diamond") {
            // Diamond shape
            const cx = x + nodeWidth / 2;
            const cy = y + nodeHeight / 2;
            const points = `${cx},${y} ${x + nodeWidth},${cy} ${cx},${y + nodeHeight} ${x},${cy}`;

            return (
                <g key={node.id}>
                    <polygon
                        points={points}
                        fill="#1e293b"
                        stroke="#f59e0b"
                        strokeWidth={1}
                    />
                    <text
                        x={cx}
                        y={cy}
                        textAnchor="middle"
                        dominantBaseline="middle"
                        fill="#e2e8f0"
                        fontSize={10}
                        fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                    >
                        {node.label}
                    </text>
                </g>
            );
        }

        // Rectangle
        return (
            <g key={node.id}>
                <rect
                    x={x}
                    y={y}
                    width={nodeWidth}
                    height={nodeHeight}
                    rx={4}
                    fill="#1e293b"
                    stroke="#10b981"
                    strokeWidth={1}
                />
                <text
                    x={x + nodeWidth / 2}
                    y={y + nodeHeight / 2}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fill="#e2e8f0"
                    fontSize={10}
                    fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                >
                    {node.label}
                </text>
            </g>
        );
    };

    return (
        <svg
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-auto"
        >
            {/* Background */}
            <rect width={width} height={height} fill="transparent" />

            {/* Edges */}
            {edges.map((edge, i) => {
                const fromPos = nodePositions[edge.from];
                const toPos = nodePositions[edge.to];

                if (!fromPos || !toPos) return null;

                const x1 = fromPos.x + nodeWidth / 2;
                const y1 = fromPos.y + nodeHeight;
                const x2 = toPos.x + nodeWidth / 2;
                const y2 = toPos.y;

                return (
                    <g key={i}>
                        <line
                            x1={x1}
                            y1={y1}
                            x2={x2}
                            y2={y2}
                            stroke="#64748b"
                            strokeWidth={1.5}
                            markerEnd="url(#flowArrowhead)"
                        />
                        {edge.label && (
                            <text
                                x={(x1 + x2) / 2}
                                y={(y1 + y2) / 2 - 5}
                                textAnchor="middle"
                                fill="#94a3b8"
                                fontSize={9}
                                fontFamily="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
                            >
                                {edge.label}
                            </text>
                        )}
                    </g>
                );
            })}

            {/* Nodes */}
            {nodes.map(renderNode)}

            {/* Arrow marker definition */}
            <defs>
                <marker
                    id="flowArrowhead"
                    markerWidth="10"
                    markerHeight="7"
                    refX="9"
                    refY="3.5"
                    orient="auto"
                >
                    <polygon points="0 0, 10 3.5, 0 7" fill="#64748b" />
                </marker>
            </defs>
        </svg>
    );
};

/**
 * Main SimpleDiagram component
 */
export const SimpleDiagram: React.FC<SimpleDiagramProps> = ({ chart, className = "" }) => {
    const trimmedChart = chart.trim();

    // Determine diagram type
    if (trimmedChart.startsWith("sequenceDiagram")) {
        const { participants, messages } = parseSequenceDiagram(trimmedChart);

        if (participants.length === 0) {
            return (
                <div className={`my-4 p-4 rounded-lg bg-red-500/10 border border-red-500/20 ${className}`}>
                    <div className="text-sm text-red-400">Invalid sequence diagram</div>
                    <pre className="text-xs text-white/50 mt-2">{chart}</pre>
                </div>
            );
        }

        return (
            <div
                className={`my-4 p-4 rounded-lg bg-black/20 border border-white/10 overflow-x-auto ${className}`}
            >
                <SequenceDiagram participants={participants} messages={messages} />
            </div>
        );
    }

    if (trimmedChart.match(/^flowchart\s+(TD|LR|RL|BT)/i)) {
        const { nodes, edges } = parseFlowchart(trimmedChart);

        if (nodes.length === 0) {
            return (
                <div className={`my-4 p-4 rounded-lg bg-red-500/10 border border-red-500/20 ${className}`}>
                    <div className="text-sm text-red-400">Invalid flowchart</div>
                    <pre className="text-xs text-white/50 mt-2">{chart}</pre>
                </div>
            );
        }

        return (
            <div
                className={`my-4 p-4 rounded-lg bg-black/20 border border-white/10 overflow-x-auto ${className}`}
            >
                <Flowchart nodes={nodes} edges={edges} />
            </div>
        );
    }

    // Unknown diagram type
    return (
        <div className={`my-4 p-4 rounded-lg bg-red-500/10 border border-red-500/20 ${className}`}>
            <div className="text-sm text-red-400 mb-2">Unsupported diagram type</div>
            <div className="text-xs text-white/50">Supported types: sequenceDiagram, flowchart TD/LR/RL/BT</div>
            <pre className="text-xs text-white/50 mt-2">{chart}</pre>
        </div>
    );
};

export default SimpleDiagram;
