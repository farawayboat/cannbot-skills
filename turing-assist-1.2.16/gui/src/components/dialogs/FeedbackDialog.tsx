import { usePostHog } from "posthog-js/react";
import { useTranslation } from "react-i18next";
import { Button, Input, SecondaryButton } from "..";
import { useAppDispatch } from "../../redux/hooks";
import { setDialogMessage, setShowDialog } from "../../redux/slices/uiSlice";

export default function FeedbackDialog() {
  const { t } = useTranslation();
  const posthog = usePostHog();
  const dispatch = useAppDispatch();

  return (
    <div className="mx-auto flex max-w-md flex-col p-6 pt-8">
      <div className="flex items-center gap-2 text-lg font-medium">
        <span>👋</span>
        <span>{t("dialogs.feedback.title")}</span>
      </div>

      <p className="text-foreground text-sm leading-relaxed">
        {t("dialogs.feedback.alwaysWorking")} {t("dialogs.feedback.interestedInSharing")}
      </p>

      <form
        onSubmit={(e: any) => {
          e.preventDefault();
          posthog?.capture("user_interest_form", {
            name: e.target.elements[0].value,
            email: e.target.elements[1].value,
          });
          dispatch(
            setDialogMessage(
              <div className="p-6 text-center">
                <div className="mb-2 text-lg">✓ {t("dialogs.feedback.thankYou")}</div>
                <p className="text-foreground text-sm">
                  {t("dialogs.feedback.wellBeInTouch")}
                </p>
              </div>,
            ),
          );

          // Auto-close after 2 seconds
          setTimeout(() => {
            dispatch(setShowDialog(false));
            dispatch(setDialogMessage(undefined));
          }, 2000);
        }}
        className="flex flex-col gap-3"
      >
        <Input type="text" name="name" placeholder={t("dialogs.feedback.name")} required />
        <Input type="email" name="email" placeholder={t("dialogs.feedback.email")} required />
        <div className="mt-2 flex justify-between gap-2">
          <SecondaryButton
            className="flex-1"
            type="button"
            onClick={() => {
              dispatch(setShowDialog(false));
              dispatch(setDialogMessage(undefined));
            }}
          >
            {t("dialogs.feedback.notNow")}
          </SecondaryButton>
          <Button className="flex-1" type="submit">
            {t("dialogs.feedback.submit")}
          </Button>
        </div>
      </form>

      <p className="text-description-muted text-xs">
        {t("dialogs.feedback.wellOnlyUseToReachOut")}
      </p>
    </div>
  );
}