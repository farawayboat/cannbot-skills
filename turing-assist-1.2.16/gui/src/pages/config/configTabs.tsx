import {
  ArrowLeftIcon,
  ChartBarIcon,
  CircleStackIcon,
  Cog6ToothIcon,
  CubeIcon,
  DocumentIcon,
  PencilIcon,
  SparklesIcon,
  WrenchScrewdriverIcon
} from "@heroicons/react/24/outline";
import Stats from "../stats";
import { ConfigSection } from "./components/ConfigSection";
import { ConfigsSection } from "./sections/ConfigsSection";
import { IndexingSettingsSection } from "./sections/IndexingSettingsSection";
import { ModelsSection } from "./sections/ModelsSection";
import { RulesSection } from "./sections/RulesSection";
import { SkillsSection } from "./sections/SkillsSection";
import { ToolsSection } from "./sections/ToolsSection";
import { UserSettingsSection } from "./sections/UserSettingsSection";

interface TabOption {
  id: string;
  label: string;
  component: React.ReactNode;
  icon: React.ReactNode;
}

interface TabSection {
  id: string;
  tabs: TabOption[];
  showTopDivider?: boolean;
  showBottomDivider?: boolean;
  className?: string;
}

export const getTopTabSections = (t: (key: string) => string): TabSection[] => [
  {
    id: "top",
    tabs: [
      {
        id: "back",
        label: t("tabs.back"),
        component: <div />,
        icon: <ArrowLeftIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />,
      },
    ],
  },
  {
    id: "blocks",
    showTopDivider: true,
    tabs: [
      {
        id: "models",
        label: t("tabs.models"),
        component: (
          <ConfigSection>
            <ModelsSection />
          </ConfigSection>
        ),
        icon: <CubeIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />,
      },
      {
        id: "rules",
        label: t("tabs.rules"),
        component: (
          <ConfigSection>
            <RulesSection />
          </ConfigSection>
        ),
        icon: <PencilIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />,
      },
      {
        id: "tools",
        label: t("tabs.tools"),
        component: (
          <ConfigSection>
            <ToolsSection />
          </ConfigSection>
        ),
        icon: (
          <WrenchScrewdriverIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />
        ),
      },
    ],
  },
  {
    id: "agents-orgs",
    showTopDivider: true,
    tabs: [
      {
        id: "configs",
        label: t("tabs.configs"),
        component: (
          <ConfigSection>
            <ConfigsSection />
          </ConfigSection>
        ),
        icon: <DocumentIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />,
      },
      // {
      //   id: "organizations",
      //   label: "Organizations",
      //   component: (
      //     <ConfigSection>
      //       <OrganizationsSection />
      //     </ConfigSection>
      //   ),
      //   icon: (
      //     <BuildingOfficeIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />
      //   ),
      // },
      {
        id: "skills",
        label: t("tabs.skills"),
        component: (
          <ConfigSection>
            <SkillsSection />
          </ConfigSection>
        ),
        icon: (
          <SparklesIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />
        ),
      },
      {
        id: "token-usage",
        label: t("tabs.tokenUsage"),
        component: <Stats />,
        icon: (
          <ChartBarIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />
        ),
      },
    ],
  },
  {
    id: "indexing",
    showTopDivider: true,
    tabs: [
      {
        id: "indexing",
        label: t("tabs.indexing"),
        component: (
          <ConfigSection>
            <IndexingSettingsSection />
          </ConfigSection>
        ),
        icon: (
          <CircleStackIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />
        ),
      },
    ],
  },
];

export const getBottomTabSections = (t: (key: string) => string): TabSection[] => [
  {
    id: "bottom",
    tabs: [
      {
        id: "settings",
        label: t("tabs.settings"),
        component: (
          <ConfigSection>
            <UserSettingsSection />
          </ConfigSection>
        ),
        icon: <Cog6ToothIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />,
      },
      // {
      //   id: "help",
      //   label: "Help",
      //   component: (
      //     <ConfigSection>
      //       <HelpSection />
      //     </ConfigSection>
      //   ),
      //   icon: (
      //     <QuestionMarkCircleIcon className="xs:h-4 xs:w-4 h-3 w-3 flex-shrink-0" />
      //   ),
      // },
    ],
  },
];

export const getAllTabs = (t: (key: string) => string): TabOption[] => {
  return [...getTopTabSections(t), ...getBottomTabSections(t)].flatMap(
    (section) => section.tabs,
  );
};

export const topTabSections = getTopTabSections(() => "");
export const bottomTabSections = getBottomTabSections(() => "");