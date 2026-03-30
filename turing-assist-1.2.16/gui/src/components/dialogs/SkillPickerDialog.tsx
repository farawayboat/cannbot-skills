import { MagnifyingGlassIcon, XMarkIcon } from "@heroicons/react/24/outline";
import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import styled from "styled-components";
import { defaultBorderRadius, vscBackground, vscForeground } from "..";

interface Skill {
  name: string;
  description: string;
  location?: string;
}

interface SkillPickerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  skills: Skill[];
  isLoading?: boolean;
  onSelect: (skillName: string) => void;
}

const DialogOverlay = styled.div`
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-color: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 100000;
`;

const DialogContent = styled.div`
  background-color: ${vscBackground};
  color: ${vscForeground};
  border-radius: ${defaultBorderRadius};
  width: 90%;
  max-width: 600px;
  max-height: 80vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 10px 25px rgba(0, 0, 0, 0.3);
`;

const DialogHeader = styled.div`
  padding: 16px 20px;
  border-bottom: 1px solid rgba(128, 128, 128, 0.2);
  display: flex;
  align-items: center;
  justify-content: space-between;
`;

const DialogTitle = styled.h2`
  font-size: 18px;
  font-weight: 600;
  margin: 0;
`;

const CloseButton = styled.button`
  background: none;
  border: none;
  color: ${vscForeground};
  cursor: pointer;
  padding: 4px;
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  
  &:hover {
    background-color: rgba(128, 128, 128, 0.1);
  }
`;

const SearchContainer = styled.div`
  padding: 16px 20px;
  border-bottom: 1px solid rgba(128, 128, 128, 0.2);
`;

const SearchInput = styled.input`
  width: 100%;
  box-sizing: border-box;
  padding: 10px 12px 10px 40px;
  border: 1px solid rgba(128, 128, 128, 0.3);
  border-radius: 6px;
  background-color: rgba(128, 128, 128, 0.05);
  color: ${vscForeground};
  font-size: 14px;
  
  &:focus {
    outline: none;
    border-color: rgba(128, 128, 128, 0.5);
  }
  
  &::placeholder {
    color: rgba(128, 128, 128, 0.5);
  }
`;

const SearchIconWrapper = styled.div`
  position: absolute;
  left: 28px;
  top: 50%;
  transform: translateY(-50%);
  color: rgba(128, 128, 128, 0.5);
`;

const SkillsList = styled.div`
  flex: 1;
  overflow-y: auto;
  padding: 8px;
`;

const SkillItem = styled.button<{ active: boolean }>`
  width: 100%;
  padding: 12px 16px;
  border: none;
  background: none;
  color: ${vscForeground};
  text-align: left;
  border-radius: 6px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 4px;
  background-color: ${(props) => (props.active ? "rgba(128, 128, 128, 0.1)" : "transparent")};
  
  &:hover {
    background-color: rgba(128, 128, 128, 0.1);
  }
  
  &:active {
    background-color: rgba(128, 128, 128, 0.15);
  }
`;

const SkillName = styled.span`
  font-weight: 600;
  font-size: 14px;
`;

const SkillDescription = styled.span`
  font-size: 12px;
  color: rgba(128, 128, 128, 0.7);
  line-height: 1.4;
`;

const EmptyState = styled.div`
  padding: 40px 20px;
  text-align: center;
  color: rgba(128, 128, 128, 0.7);
  font-size: 14px;
`;

const LoadingState = styled.div`
  padding: 40px 20px;
  text-align: center;
  color: rgba(128, 128, 128, 0.7);
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
`;

export const SkillPickerDialog = memo(function SkillPickerDialog({
  open,
  onOpenChange,
  skills,
  isLoading = false,
  onSelect,
}: SkillPickerDialogProps) {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const filteredSkills = useMemo(() => {
    if (!search) return skills;
    const lowerSearch = search.toLowerCase();
    return skills.filter(
      (skill) =>
        skill.name.toLowerCase().includes(lowerSearch) ||
        skill.description.toLowerCase().includes(lowerSearch)
    );
  }, [skills, search]);

  useEffect(() => {
    if (open) {
      setSearch("");
      setActiveIndex(0);
      requestAnimationFrame(() => {
        searchInputRef.current?.focus();
      });
    }
  }, [open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [filteredSkills.length, search]);

  useEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const active = list.querySelector("[data-active=true]");
    if (active) {
      active.scrollIntoView({ block: "nearest" });
    }
  }, [activeIndex]);

  const handleSelect = useCallback(
    (skill: Skill) => {
      onSelect(skill.name);
      onOpenChange(false);
    },
    [onSelect, onOpenChange]
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (filteredSkills.length === 0) return;

      switch (e.key) {
        case "ArrowDown": {
          e.preventDefault();
          setActiveIndex((i) => (i + 1) % filteredSkills.length);
          break;
        }
        case "ArrowUp": {
          e.preventDefault();
          setActiveIndex(
            (i) => (i - 1 + filteredSkills.length) % filteredSkills.length
          );
          break;
        }
        case "Enter": {
          e.preventDefault();
          const selected = filteredSkills[activeIndex];
          if (selected) handleSelect(selected);
          break;
        }
        case "Escape": {
          e.preventDefault();
          onOpenChange(false);
          break;
        }
      }
    },
    [filteredSkills, activeIndex, handleSelect, onOpenChange]
  );

  if (!open) return null;

  return (
    <DialogOverlay onClick={() => onOpenChange(false)}>
      <DialogContent
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        <DialogHeader>
          <DialogTitle>{t("dialogs.skills.title")}</DialogTitle>
          <CloseButton onClick={() => onOpenChange(false)}>
            <XMarkIcon className="h-5 w-5" />
          </CloseButton>
        </DialogHeader>

        <SearchContainer>
          <div style={{ position: "relative" }}>
            <SearchIconWrapper>
              <MagnifyingGlassIcon className="h-4 w-4" />
            </SearchIconWrapper>
            <SearchInput
              ref={searchInputRef}
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t("dialogs.skills.searchSkills")}
            />
          </div>
        </SearchContainer>

        <SkillsList ref={listRef}>
          {isLoading ? (
            <LoadingState>Loading skills...</LoadingState>
          ) : filteredSkills.length === 0 ? (
            <EmptyState>
              {search ? t("skills.noSkillsFound") : "No skills available"}
            </EmptyState>
          ) : (
            filteredSkills.map((skill, idx) => (
              <SkillItem
                key={skill.name}
                active={idx === activeIndex}
                data-active={idx === activeIndex}
                onClick={() => handleSelect(skill)}
              >
                <SkillName>{skill.name}</SkillName>
                {skill.description && (
                  <SkillDescription>{skill.description}</SkillDescription>
                )}
              </SkillItem>
            ))
          )}
        </SkillsList>
      </DialogContent>
    </DialogOverlay>
  );
});