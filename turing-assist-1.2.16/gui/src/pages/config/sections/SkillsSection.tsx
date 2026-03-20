import {
  DocumentArrowDownIcon,
  EllipsisVerticalIcon,
  EyeIcon,
  EyeSlashIcon,
  PencilIcon,
  TrashIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { useContext, useEffect, useMemo, useState } from "react";
import Alert from "../../../components/gui/Alert";
import { ToolTip } from "../../../components/gui/Tooltip";
import {
  Button,
  Card,
  EmptyState,
  Listbox,
  ListboxButton,
  ListboxOption,
  ListboxOptions,
} from "../../../components/ui";
import { IdeMessengerContext } from "../../../context/IdeMessenger";
import { useAppDispatch, useAppSelector } from "../../../redux/hooks";
import {
  createSkill,
  deleteSkill,
  loadSkills,
  toggleSkill,
} from "../../../redux/thunks/skillsThunks";
import { SkillStatus } from "../../../types/skills";
import { ConfigHeader } from "../components/ConfigHeader";

interface SkillPreviewProps {
  skill: SkillStatus;
  onToggle: (id: string, enabled: boolean) => void;
  onDelete: (id: string) => void;
  onEdit: (id: string) => void;
}

function SkillPreview({ skill, onToggle, onDelete, onEdit }: SkillPreviewProps) {
  const statusColor = {
    loaded: "bg-success",
    error: "bg-error",
    disabled: "bg-description-muted",
  };

  const statusTooltip = {
    loaded: "Active",
    error: "Error loading skill",
    disabled: "Disabled",
  };

  // Truncate description if too long
  const maxDescLength = 50;
  const truncatedDesc = skill.description && skill.description.length > maxDescLength
    ? skill.description.substring(0, maxDescLength) + "..."
    : skill.description;

  return (
    <div className="flex items-center justify-between py-2 px-3 hover:bg-bg-subtle">
      <div className="flex items-center gap-3 flex-1">
        <ToolTip content={statusTooltip[skill.status]}>
          <div
            className={`h-2 w-2 flex-shrink-0 rounded-full ${statusColor[skill.status]}`}
          />
        </ToolTip>
        <div className="flex-1">
          <h3 className="my-0 text-sm font-medium">{skill.name}</h3>
          {skill.description && (
            <ToolTip content={skill.description}>
              <p className="my-0 text-xs text-description-muted">{truncatedDesc}</p>
            </ToolTip>
          )}
        </div>
      </div>

      <div className="flex items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onEdit(skill.id)}
          className="h-8 w-8 p-0"
        >
          <PencilIcon className="h-4 w-4" />
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onToggle(skill.id, !skill.enabled)}
          className="h-8 w-8 p-0"
        >
          {skill.enabled ? (
            <EyeIcon className="h-4 w-4" />
          ) : (
            <EyeSlashIcon className="h-4 w-4" />
          )}
        </Button>
        <Listbox>
          <ListboxButton className="h-8 w-8 p-0">
            <EllipsisVerticalIcon className="h-4 w-4" />
          </ListboxButton>
          <ListboxOptions className="min-w-fit" anchor="bottom end">
            <ListboxOption
              value="delete skill"
              className="justify-start gap-x-1.5"
              onClick={() => onDelete(skill.id)}
            >
              <TrashIcon className="h-4 w-4" />
              Delete
            </ListboxOption>
          </ListboxOptions>
        </Listbox>
      </div>
    </div>
  );
}

export function SkillsSection() {
  console.log("[SkillsSection] Component rendering");
  const dispatch = useAppDispatch();
  const skillsState = useAppSelector((state) => state.skills);
  const skills = useMemo(() => skillsState?.skills ?? [], [skillsState?.skills]);
  const loading = useMemo(() => skillsState?.loading ?? false, [skillsState?.loading]);
  const error = useMemo(() => skillsState?.error, [skillsState?.error]);
  const ideMessenger = useContext(IdeMessengerContext);

  console.log("[SkillsSection] Current state:", { skills, loading, error });

  const [showUploadDialog, setShowUploadDialog] = useState(false);
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const [skillToDelete, setSkillToDelete] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  useEffect(() => {
    console.log("[SkillsSection] useEffect triggered, dispatching loadSkills");
    dispatch(loadSkills());
  }, [dispatch]);

  const handleToggleSkill = (id: string, enabled: boolean) => {
    dispatch(toggleSkill({ id, enabled }));
  };

  const handleDeleteSkill = (id: string) => {
    setSkillToDelete(id);
    setShowDeleteDialog(true);
  };

  const confirmDeleteSkill = () => {
    if (skillToDelete !== null) {
      const skill = skills.find((s) => s.id === skillToDelete);
      if (skill) {
        dispatch(deleteSkill({ id: skillToDelete, enabled: skill.enabled }));
      }
      setShowDeleteDialog(false);
      setSkillToDelete(null);
    }
  };

  const cancelDeleteSkill = () => {
    setShowDeleteDialog(false);
    setSkillToDelete(null);
  };

  const handleEditSkill = async (id: string) => {
    const skill = skills.find((s) => s.id === id);
    if (skill !== undefined) {
      // skill.path already contains the correct directory path (skills or skills-disabled)
      // based on the skill's enabled state
      const skillMdPath = skill.path.endsWith('/') 
        ? skill.path + 'SKILL.md' 
        : skill.path + '/SKILL.md';
      
      // Convert Windows path to URI format
      const uriPath = skillMdPath.replace(/\\/g, '/');
      const fileUri = uriPath.startsWith('file://') ? uriPath : `file:///${uriPath}`;
      
      void ideMessenger.ide.openFile(fileUri);
    }
  };

  const handleUploadSkill = async () => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".zip";
    
    input.onchange = async (e) => {
      const file = (e.target as HTMLInputElement).files?.[0];
      if (!file) return;
      
      setIsUploading(true);
      setUploadError(null);
      
      try {
        console.log("[SkillsSection] Uploading skill zip:", file.name);
        
        const arrayBuffer = await file.arrayBuffer();
        const base64 = btoa(String.fromCharCode(...new Uint8Array(arrayBuffer)));
        
        const result = await ideMessenger.request("skills/uploadZip", {
          fileName: file.name,
          fileData: base64,
        });
        
        if (result.status === "success" && result.content?.success) {
          console.log("[SkillsSection] Skill uploaded successfully:", result);
          setShowUploadDialog(false);
          await dispatch(loadSkills());
        } else if (result.status === "error") {
          setUploadError(result.error || "Failed to upload skill");
        } else {
          setUploadError("Failed to upload skill");
        }
      } catch (error) {
        console.error("[SkillsSection] Error uploading skill:", error);
        setUploadError(error instanceof Error ? error.message : "Failed to upload skill");
      } finally {
        setIsUploading(false);
      }
    };
    
    input.click();
  };

  return (
    <>
      <ConfigHeader
        title="Skills"
        subtext="Manage custom AI skills for specific tasks"
        className="mb-2"
      />

      {error && (
        <Alert type="error" size="sm" className="mb-4">
          <span className="text-xs">{error}</span>
        </Alert>
      )}

      <div className="mb-4">
        <ConfigHeader
          className="pr-2"
          title="Available Skills"
          variant="sm"
          onAddClick={() => setShowUploadDialog(true)}
          addButtonTooltip="Upload skill from zip file"
        />
      </div>

      {showUploadDialog && (
        <Card className="mb-4 p-4">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="mb-0 text-sm font-medium">Upload Skill from Zip File</h3>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setShowUploadDialog(false);
                setUploadError(null);
              }}
              className="h-6 w-6 p-0"
            >
              <XMarkIcon className="h-4 w-4" />
            </Button>
          </div>
          
          <p className="mb-4 text-sm text-gray-600">
            Select a zip file containing a skill to upload.
          </p>
          
          {uploadError && (
            <Alert type="error" size="sm" className="mb-4">
              <span className="text-xs">{uploadError}</span>
            </Alert>
          )}
          
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setShowUploadDialog(false);
                setUploadError(null);
              }}
            >
              Cancel
            </Button>
            <Button
              size="sm"
              onClick={handleUploadSkill}
              disabled={isUploading}
              className="flex items-center gap-2"
            >
              {isUploading ? (
                <>
                  <span className="animate-spin h-4 w-4 border-2 border-current border-t-transparent rounded-full" />
                  Uploading...
                </>
              ) : (
                <>
                  <DocumentArrowDownIcon className="h-4 w-4" />
                  Select Zip File
                </>
              )}
            </Button>
          </div>
        </Card>
      )}

      {showDeleteDialog && (
        <Card className="mb-4 p-4">
          <h3 className="mb-4 text-sm font-medium">Delete Skill</h3>
          <p className="mb-4 text-sm text-gray-600">
            Are you sure you want to delete this skill? This action cannot be undone.
          </p>
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={cancelDeleteSkill}
            >
              Cancel
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={confirmDeleteSkill}
              className="text-error border-error hover:bg-error/10"
            >
              Delete
            </Button>
          </div>
        </Card>
      )}

      {loading ? (
        <Card>
          <EmptyState message="Loading skills..." />
        </Card>
      ) : skills.length > 0 ? (
        <Card>
          {skills.map((skill) => (
            <SkillPreview
              key={skill.id}
              skill={skill}
              onToggle={handleToggleSkill}
              onDelete={handleDeleteSkill}
              onEdit={handleEditSkill}
            />
          ))}
        </Card>
      ) : (
        <Card>
          <EmptyState message="No skills found." />
        </Card>
      )}
    </>
  );
}