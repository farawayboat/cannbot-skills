import { useTranslation } from "react-i18next";
import { AnimatedEllipsis } from "../../../AnimatedEllipsis";

export function GeneratingIndicator({
  text,
  testId,
}: {
  text?: string;
  testId?: string;
}) {
  const { t } = useTranslation();
  const displayText = text ?? t("toolbar.generating");
  return (
    <div className="text-description flex items-center" data-testid={testId}>
      <span className="text-xs">{displayText}</span>
      <AnimatedEllipsis />
    </div>
  );
}