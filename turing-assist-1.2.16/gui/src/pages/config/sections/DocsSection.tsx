import { useTranslation } from "react-i18next";
import { useDispatch } from "react-redux";
import AddDocsDialog from "../../../components/dialogs/AddDocsDialog";
import { Card } from "../../../components/ui";
import { setDialogMessage, setShowDialog } from "../../../redux/slices/uiSlice";
import { ConfigHeader } from "../components/ConfigHeader";
import DocsIndexingStatuses from "./docs/DocsSection";

export function DocsSection() {
  const { t } = useTranslation();
  const dispatch = useDispatch();

  function handleAddDocs() {
    dispatch(setShowDialog(true));
    dispatch(setDialogMessage(<AddDocsDialog />));
  }

  return (
    <div>
      <ConfigHeader
        title={t("docs.title")}
        onAddClick={handleAddDocs}
        addButtonTooltip={t("docs.addDocumentation")}
        variant="sm"
      />

      <Card>
        <div className="py-2">
          <DocsIndexingStatuses />
        </div>
      </Card>
    </div>
  );
}