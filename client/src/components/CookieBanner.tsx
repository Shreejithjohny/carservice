import { useEffect } from "react";
import { Link } from "react-router-dom";
import { decide, useConsent } from "../consent";
import { useLanguage } from "../hooks/useLanguage";

const BUTTON = "flex-1 rounded-2xl border-2 border-brand px-4 py-2.5 text-sm font-bold text-brand-fg hover:bg-brand/10 sm:flex-none";

/** Asks once about the optional services. Both answers look the same and take one press. */
export function CookieBanner() {
  const { decided } = useConsent();
  const { t } = useLanguage();

  // Room at the end of the page, so the banner never hides the last buttons
  useEffect(() => {
    document.body.style.paddingBottom = decided ? "" : "16rem";
    return () => {
      document.body.style.paddingBottom = "";
    };
  }, [decided]);

  if (decided) return null;
  return (
    <section
      aria-label={t("consent.title")}
      className="fixed inset-x-3 bottom-20 z-40 mx-auto max-w-3xl rounded-3xl border border-zinc-300 bg-white p-4 text-zinc-900 shadow-2xl dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100 md:bottom-4"
    >
      <h2 className="font-extrabold">{t("consent.title")}</h2>
      <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">{t("consent.text")}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className={BUTTON} onClick={() => decide({ maps: false, google: false })}>
          {t("consent.reject")}
        </button>
        <button type="button" className={BUTTON} onClick={() => decide({ maps: true, google: true })}>
          {t("consent.accept")}
        </button>
        <Link to="/cookies" className="px-2 py-2 text-sm font-semibold underline">
          {t("consent.choose")}
        </Link>
      </div>
    </section>
  );
}
