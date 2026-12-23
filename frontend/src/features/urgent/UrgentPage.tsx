import { ReviewWorkspace } from "@/features/reviews/ReviewsPage";
import { useReviewFilters } from "@/features/reviews/filters";
import { useI18n } from "@/i18n/i18n";

const HIGH_ONLY = { urgency: ["high"] };

/** HIGH urgency inbox: urgency is fixed to high; open items are shown unless the user picks another status. */
export function UrgentPage() {
  const { t } = useI18n();
  const { filters } = useReviewFilters();
  const fixed = filters.status?.length ? HIGH_ONLY : { ...HIGH_ONLY, status: ["open"] };
  return (
    <ReviewWorkspace
      title={t("urgent.title")}
      subtitle={t("urgent.subtitle")}
      fixed={fixed}
      hide={["urgency"]}
      emptyText={t("urgent.zero")}
    />
  );
}
