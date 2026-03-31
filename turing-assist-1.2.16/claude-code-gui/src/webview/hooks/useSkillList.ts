import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { SkillItem } from "../components/Chat/SkillDropdown";

interface UseSkillListResult {
    skills: SkillItem[];
    isLoading: boolean;
    error: string | null;
    refetch: () => void;
    fetchCliSkills: () => void;
}

// Only CLI skills are cached
let cliSkillsCache: SkillItem[] | null = null;
let isFetchingCliSkills = false;

export function useSkillList(): UseSkillListResult {
    const [cliSkills, setCliSkills] = useState<SkillItem[]>(cliSkillsCache || []);
    const [localSkills, setLocalSkills] = useState<SkillItem[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const hasRequestedRef = useRef(false);

    // Fetch CLI skills (cached)
    const fetchCliSkills = useCallback((forceRefresh: boolean = false) => {
        console.log(
            "[useSkillList] fetchCliSkills called, isFetching:",
            isFetchingCliSkills,
            "hasCache:",
            !!cliSkillsCache,
            "forceRefresh:",
            forceRefresh,
        );
        if (!forceRefresh && (isFetchingCliSkills || cliSkillsCache)) {
            console.log("[useSkillList] Skipping CLI fetch - already fetching or cached");
            return;
        }

        isFetchingCliSkills = true;
        setIsLoading(true);
        setError(null);

        console.log("[useSkillList] Posting fetchClaudeCliSkills message to extension");
        (window as any).vscode?.postMessage({
            type: "fetchClaudeCliSkills",
            forceRefresh,
        });
    }, []);

    // Fetch local skills (user + built-in) - always real-time
    const fetchLocalSkills = useCallback(() => {
        console.log("[useSkillList] fetchLocalSkills called - fetching real-time from extension");

        (window as any).vscode?.postMessage({
            type: "loadSkills",
        });
    }, []);

    // Initial fetch - only local skills, CLI skills fetched on demand
    useEffect(() => {
        console.log("[useSkillList] Initial fetch - local skills only");

        // Always fetch local skills in real-time
        fetchLocalSkills();
    }, [fetchLocalSkills]);

    // Listen for CLI skills response
    useEffect(() => {
        const handleMessage = (event: MessageEvent) => {
            const message = event.data;
            console.log("[useSkillList] Received message type:", message?.type);

            if (message?.type === "claudeCliSkills") {
                console.log("[useSkillList] Received claudeCliSkills message:", message);
                isFetchingCliSkills = false;
                setIsLoading(false);

                if (message.error) {
                    console.error("[useSkillList] Error from extension:", message.error);
                    setError(message.error);
                } else if (message.skills) {
                    console.log("[useSkillList] Received CLI skills count:", message.skills.length);
                    const skills: SkillItem[] = message.skills.map((s: any) => {
                        const rawName = s.name || s["技能名称"] || "";
                        return {
                            name: rawName.startsWith("/") ? rawName.slice(1) : rawName,
                            description: s.description || s["技能描述"] || "",
                        };
                    });
                    cliSkillsCache = skills;
                    setCliSkills(skills);
                    setError(null);
                    console.log(
                        "[useSkillList] CLI skills cached:",
                        skills.map((s) => s.name).join(", "),
                    );
                }
            }

            // Listen for local skills data (real-time)
            // This is sent when:
            // - Initial load
            // - Skill deleted (after _deleteSkill -> _loadSkills)
            // - Skill toggled (after _toggleSkill -> _loadSkills)
            // - Skill uploaded (after _uploadSkill -> _loadSkills)
            // Clear CLI cache when local skills are updated to ensure new skills appear immediately
            if (message?.type === "skillsData") {
                console.log(
                    "[useSkillList] Received skillsData (local skills):",
                    message.skills?.length || 0,
                );
                // Clear CLI cache when local skills are updated
                if (cliSkillsCache !== null) {
                    console.log("[useSkillList] Clearing CLI cache due to local skills update");
                    cliSkillsCache = null;
                    setCliSkills([]);
                    // Auto-refetch CLI skills after clearing cache
                    isFetchingCliSkills = false;
                    fetchCliSkills(true);
                }
                console.log("[useSkillList] skillsData content:", message.skills);

                if (message.skills && Array.isArray(message.skills)) {
                    console.log(
                        "[useSkillList] All skills before filter:",
                        message.skills.map((s: any) => ({
                            name: s.metadata?.name,
                            enabled: s.enabled,
                            isBuiltIn: s.isBuiltIn,
                        })),
                    );
                    const skills: SkillItem[] = message.skills
                        .filter((s: any) => s.enabled)
                        .map((s: any) => ({
                            name: s.metadata?.name || "",
                            description: s.metadata?.description || "",
                        }));

                    console.log(
                        "[useSkillList] Filtered enabled skills:",
                        skills.map((s) => s.name).join(", "),
                    );
                    setLocalSkills(skills);
                    console.log("[useSkillList] Local skills updated, count:", skills.length);
                }
            }
        };

        window.addEventListener("message", handleMessage);
        return () => window.removeEventListener("message", handleMessage);
    }, []);

    const refetch = useCallback(() => {
        console.log("[useSkillList] Refetch requested");
        // Clear CLI cache
        cliSkillsCache = null;
        hasRequestedRef.current = false;
        isFetchingCliSkills = false;
        setCliSkills([]);
        setError(null);
        // Fetch both (force refresh for CLI)
        fetchCliSkills(true);
        fetchLocalSkills();
    }, [fetchCliSkills, fetchLocalSkills]);

    const mergedSkills = useMemo(() => {
        // Merge and deduplicate - local skills take priority over CLI skills
        const skillMap = new Map<string, SkillItem>();

        // Add CLI skills first
        cliSkills.forEach((skill) => {
            skillMap.set(skill.name.toLowerCase(), skill);
        });

        // Add local skills (will override CLI if same name)
        localSkills.forEach((skill) => {
            skillMap.set(skill.name.toLowerCase(), skill);
        });

        const allSkills = Array.from(skillMap.values());
        console.log(
            "[useSkillList] Merged skills - CLI:",
            cliSkills.length,
            "Local:",
            localSkills.length,
            "Total unique:",
            allSkills.length,
        );
        return allSkills;
    }, [cliSkills, localSkills]);

    return {
        skills: mergedSkills,
        isLoading,
        error,
        refetch,
        fetchCliSkills: () => fetchCliSkills(false),
    };
}

export default useSkillList;