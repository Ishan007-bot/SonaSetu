// Strings for the M4 screens. Hindi, Bengali, Kannada and Tamil are added in the polish phase
// (plan.md timeline); keys stay the same.
import i18n from "i18next";
import { initReactI18next } from "react-i18next";

const en = {
  nav: { home: "Home", issue: "Issue gold", issueShort: "Issue", return: "Return", compliance: "GST", voice: "Voice", outbox: "Sync" },
  status: {
    draft: "Ready to issue", issued: "With karigar", in_progress: "In progress", returned: "Returned",
    reconciled: "Reconciled", settled: "Settled", disputed: "Disputed", cancelled: "Cancelled",
    pending: "Waiting to seal", syncing: "Sealing…", synced: "Sealed", failed: "Needs attention",
  },
  sync: { allSealed: "All sealed", offline: "Offline", waiting_one: "{{count}} waiting", waiting_other: "{{count}} waiting" },
};

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en } },
  lng: "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;
