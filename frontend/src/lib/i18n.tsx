import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type AppLocale = "en" | "te" | "hi";

export const LOCALE_OPTIONS: { code: AppLocale; label: string; speechLang: string }[] = [
  { code: "en", label: "English", speechLang: "en-IN" },
  { code: "te", label: "తెలుగు", speechLang: "te-IN" },
  { code: "hi", label: "हिन्दी", speechLang: "hi-IN" },
];

const MESSAGES = {
  en: {
    "header.businessOverview": "Business overview",
    "nav.home": "Home",
    "nav.myBusiness": "My business",
    "nav.analysis": "Analysis",
    "nav.roadmap": "Roadmap",
    "nav.reports": "Reports",
    "nav.settings": "Settings",
    "sidebar.myBusinessLabel": "My business",
    "sidebar.chooseBusiness": "Select business",
    "sidebar.yourBusinesses": "Your businesses",
    "sidebar.newBusiness": "New business",
    "account.myProfile": "My profile",
    "account.accountSettings": "Account settings",
    "account.businessSettings": "Business settings",
    "account.logout": "Logout",
    "notifications.title": "Notifications",
    "notifications.empty": "No notifications right now.",
    "notifications.viewAll": "View all notifications",
    "welcome.returning": "Welcome back, {name}",
    "welcome.returningSub": "Review your business performance or ask GuidAI a question.",
    "welcome.newUser": "Welcome to GuidAI",
    "welcome.newUserSub": "Tell us about your business idea to get started.",
    "welcome.startSetup": "Start business setup",
    "welcome.resumeSetup": "Resume setup",
    "welcome.fieldsCompleted": "{completed} of {total} required fields completed",
    "ai.placeholder": "Ask about your business, market or finances",
    "ai.voiceInput": "Voice input",
    "ai.listening": "Listening...",
    "ai.send": "Send question",
    "ai.retry": "Retry",
    "ai.errorDefault": "Unable to send your question. Please try again.",
    "modules.businessProfile": "Business profile",
    "modules.marketResearch": "Market research",
    "modules.competitors": "Competitors",
    "modules.financials": "Financials",
    "modules.compliance": "Compliance",
    "modules.growthStrategy": "Growth strategy",
    "finance.title": "Financial overview",
    "finance.monthly": "Monthly",
    "finance.quarterly": "Quarterly",
    "finance.yearly": "Yearly",
    "finance.revenue": "Revenue",
    "finance.expenses": "Expenses",
    "finance.netProfit": "Net profit",
    "finance.actualLabel": "Actuals",
    "finance.projectedLabel": "Projected",
    "finance.noRecords": "No financial records available yet.",
    "finance.noRecordsSub": "Record your actual sales and expenses or review financial projections.",
    "finance.addData": "Add financial data",
    "finance.viewProjections": "View financial projections",
    "progress.title": "Analysis progress",
    "progress.ofComplete": "{completed} of {total} complete",
    "progress.nextStep": "Next step:",
    "progress.continue": "Continue",
    "progress.allComplete": "All business analysis modules are complete.",
    "progress.viewReport": "View full report",
    "tasks.title": "Upcoming tasks",
    "tasks.viewRoadmap": "View roadmap",
    "tasks.noRoadmap": "Create your business roadmap to start tracking tasks.",
    "tasks.generateRoadmap": "Generate roadmap",
    "tasks.allComplete": "All scheduled tasks are complete.",
    "tasks.undo": "Undo",
    "tasks.completedToast": "Task marked complete",
    "tasks.undoneToast": "Task restored",
  },
  te: {
    "header.businessOverview": "వ్యాపార అవలోకనం",
    "nav.home": "హోమ్",
    "nav.myBusiness": "నా వ్యాపారం",
    "nav.analysis": "విశ్లేషణ",
    "nav.roadmap": "రోడ్‌మ్యాప్",
    "nav.reports": "నివేదికలు",
    "nav.settings": "సెట్టింగ్‌లు",
    "sidebar.myBusinessLabel": "నా వ్యాపారం",
    "sidebar.chooseBusiness": "వ్యాపారాన్ని ఎంచుకోండి",
    "sidebar.yourBusinesses": "మీ వ్యాపారాలు",
    "sidebar.newBusiness": "కొత్త వ్యాపారం",
    "account.myProfile": "నా ప్రొఫైల్",
    "account.accountSettings": "ఖాతా సెట్టింగ్‌లు",
    "account.businessSettings": "వ్యాపార సెట్టింగ్‌లు",
    "account.logout": "లాగ్ అవుట్",
    "notifications.title": "నోటిఫికేషన్‌లు",
    "notifications.empty": "ప్రస్తుతం నోటిఫికేషన్‌లు లేవు.",
    "notifications.viewAll": "అన్ని నోటిఫికేషన్‌లు చూడండి",
    "welcome.returning": "తిరిగి స్వాగతం, {name}",
    "welcome.returningSub": "మీ వ్యాపార పనితీరును సమీక్షించండి లేదా GuidAI ని ప్రశ్న అడగండి.",
    "welcome.newUser": "GuidAI కి స్వాగతం",
    "welcome.newUserSub": "ప్రారంభించడానికి మీ వ్యాపార ఆలోచన గురించి మాకు చెప్పండి.",
    "welcome.startSetup": "వ్యాపార సెటప్ ప్రారంభించండి",
    "welcome.resumeSetup": "సెటప్ కొనసాగించండి",
    "welcome.fieldsCompleted": "{total} లో {completed} అవసరమైన వివరాలు పూర్తయ్యాయి",
    "ai.placeholder": "మీ వ్యాపారం, మార్కెట్ లేదా ఆర్థిక విషయాల గురించి అడగండి",
    "ai.voiceInput": "వాయిస్ ఇన్‌పుట్",
    "ai.listening": "వింటోంది...",
    "ai.send": "ప్రశ్న పంపండి",
    "ai.retry": "మళ్లీ ప్రయత్నించండి",
    "ai.errorDefault": "మీ ప్రశ్నను పంపలేకపోయాము. దయచేసి మళ్లీ ప్రయత్నించండి.",
    "modules.businessProfile": "వ్యాపార ప్రొఫైల్",
    "modules.marketResearch": "మార్కెట్ పరిశోధన",
    "modules.competitors": "పోటీదారులు",
    "modules.financials": "ఆర్థిక వివరాలు",
    "modules.compliance": "నిబంధనలు",
    "modules.growthStrategy": "వృద్ధి వ్యూహం",
    "finance.title": "ఆర్థిక అవలోకనం",
    "finance.monthly": "నెలవారీ",
    "finance.quarterly": "త్రైమాసిక",
    "finance.yearly": "వార్షిక",
    "finance.revenue": "ఆదాయం",
    "finance.expenses": "ఖర్చులు",
    "finance.netProfit": "నికర లాభం",
    "finance.actualLabel": "వాస్తవాలు",
    "finance.projectedLabel": "అంచనాలు",
    "finance.noRecords": "ఇంకా ఆర్థిక రికార్డులు అందుబాటులో లేవు.",
    "finance.noRecordsSub": "మీ వాస్తవ అమ్మకాలు మరియు ఖర్చులను నమోదు చేయండి లేదా అంచనాలను చూడండి.",
    "finance.addData": "ఆర్థిక డేటా జోడించండి",
    "finance.viewProjections": "ఆర్థిక అంచనాలు చూడండి",
    "progress.title": "విశ్లేషణ పురోగతి",
    "progress.ofComplete": "{total} లో {completed} పూర్తయ్యాయి",
    "progress.nextStep": "తదుపరి దశ:",
    "progress.continue": "కొనసాగించండి",
    "progress.allComplete": "అన్ని వ్యాపార విశ్లేషణ మాడ్యూల్స్ పూర్తయ్యాయి.",
    "progress.viewReport": "పూర్తి నివేదిక చూడండి",
    "tasks.title": "రాబోయే పనులు",
    "tasks.viewRoadmap": "రోడ్‌మ్యాప్ చూడండి",
    "tasks.noRoadmap": "పనులను ట్రాక్ చేయడానికి మీ వ్యాపార రోడ్‌మ్యాప్‌ను రూపొందించండి.",
    "tasks.generateRoadmap": "రోడ్‌మ్యాప్ రూపొందించండి",
    "tasks.allComplete": "షెడ్యూల్ చేసిన పనులన్నీ పూర్తయ్యాయి.",
    "tasks.undo": "రద్దు చేయండి",
    "tasks.completedToast": "పని పూర్తయినట్లు గుర్తించబడింది",
    "tasks.undoneToast": "పని పునరుద్ధరించబడింది",
  },
  hi: {
    "header.businessOverview": "व्यवसाय अवलोकन",
    "nav.home": "होम",
    "nav.myBusiness": "मेरा व्यवसाय",
    "nav.analysis": "विश्लेषण",
    "nav.roadmap": "रोडमैप",
    "nav.reports": "रिपोर्ट्स",
    "nav.settings": "सेटिंग्स",
    "sidebar.myBusinessLabel": "मेरा व्यवसाय",
    "sidebar.chooseBusiness": "व्यवसाय चुनें",
    "sidebar.yourBusinesses": "आपके व्यवसाय",
    "sidebar.newBusiness": "नया व्यवसाय",
    "account.myProfile": "मेरी प्रोफ़ाइल",
    "account.accountSettings": "खाता सेटिंग्स",
    "account.businessSettings": "व्यवसाय सेटिंग्स",
    "account.logout": "लॉग आउट",
    "notifications.title": "सूचनाएं",
    "notifications.empty": "अभी कोई सूचना नहीं है।",
    "notifications.viewAll": "सभी सूचनाएं देखें",
    "welcome.returning": "वापसी पर स्वागत है, {name}",
    "welcome.returningSub": "अपने व्यवसाय के प्रदर्शन की समीक्षा करें या GuidAI से प्रश्न पूछें।",
    "welcome.newUser": "GuidAI में आपका स्वागत है",
    "welcome.newUserSub": "शुरू करने के लिए हमें अपने व्यवसाय के विचार के बारे में बताएं।",
    "welcome.startSetup": "व्यवसाय सेटअप शुरू करें",
    "welcome.resumeSetup": "सेटअप जारी रखें",
    "welcome.fieldsCompleted": "{total} में से {completed} आवश्यक फ़ील्ड पूर्ण",
    "ai.placeholder": "अपने व्यवसाय, बाज़ार या वित्त के बारे में पूछें",
    "ai.voiceInput": "वॉइस इनपुट",
    "ai.listening": "सुन रहा है...",
    "ai.send": "प्रश्न भेजें",
    "ai.retry": "पुनः प्रयास करें",
    "ai.errorDefault": "आपका प्रश्न भेजा नहीं जा सका। कृपया पुनः प्रयास करें।",
    "modules.businessProfile": "व्यवसाय प्रोफ़ाइल",
    "modules.marketResearch": "बाज़ार अनुसंधान",
    "modules.competitors": "प्रतिस्पर्धी",
    "modules.financials": "वित्तीय विवरण",
    "modules.compliance": "अनुपालन",
    "modules.growthStrategy": "विकास रणनीति",
    "finance.title": "वित्तीय अवलोकन",
    "finance.monthly": "मासिक",
    "finance.quarterly": "तिमाही",
    "finance.yearly": "वार्षिक",
    "finance.revenue": "आय",
    "finance.expenses": "खर्च",
    "finance.netProfit": "शुद्ध लाभ",
    "finance.actualLabel": "वास्तविक",
    "finance.projectedLabel": "अनुमानित",
    "finance.noRecords": "अभी तक कोई वित्तीय रिकॉर्ड उपलब्ध नहीं है।",
    "finance.noRecordsSub": "अपनी वास्तविक बिक्री और खर्च दर्ज करें या वित्तीय अनुमान देखें।",
    "finance.addData": "वित्तीय डेटा जोड़ें",
    "finance.viewProjections": "वित्तीय अनुमान देखें",
    "progress.title": "विश्लेषण प्रगति",
    "progress.ofComplete": "{total} में से {completed} पूर्ण",
    "progress.nextStep": "अगला कदम:",
    "progress.continue": "जारी रखें",
    "progress.allComplete": "सभी व्यवसाय विश्लेषण मॉड्यूल पूर्ण हो चुके हैं।",
    "progress.viewReport": "पूरी रिपोर्ट देखें",
    "tasks.title": "आगामी कार्य",
    "tasks.viewRoadmap": "रोडमैप देखें",
    "tasks.noRoadmap": "कार्यों को ट्रैक करने के लिए अपना व्यवसाय रोडमैप बनाएं।",
    "tasks.generateRoadmap": "रोडमैप बनाएं",
    "tasks.allComplete": "सभी निर्धारित कार्य पूर्ण हो चुके हैं।",
    "tasks.undo": "पूर्ववत करें",
    "tasks.completedToast": "कार्य पूर्ण चिह्नित किया गया",
    "tasks.undoneToast": "कार्य बहाल किया गया",
  },
} as const;

export type MessageKey = keyof typeof MESSAGES.en;

interface LocaleContextValue {
  locale: AppLocale;
  speechLang: string;
  setLocale: (next: AppLocale) => void;
  t: (key: MessageKey, vars?: Record<string, string | number>) => string;
}

const STORAGE_KEY = "guidai.locale";

function normalizeLocale(raw: string | null | undefined): AppLocale {
  if (!raw) return "en";
  const lower = raw.toLowerCase();
  if (lower.startsWith("te")) return "te";
  if (lower.startsWith("hi")) return "hi";
  return "en";
}

const LocaleContext = createContext<LocaleContextValue | null>(null);

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<AppLocale>(() => {
    try {
      return normalizeLocale(localStorage.getItem(STORAGE_KEY));
    } catch {
      return "en";
    }
  });

  const setLocale = useCallback((next: AppLocale) => {
    setLocaleState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const speechLang = useMemo(() => LOCALE_OPTIONS.find((o) => o.code === locale)?.speechLang ?? "en-IN", [locale]);

  const t = useCallback(
    (key: MessageKey, vars?: Record<string, string | number>) => {
      let text: string = MESSAGES[locale][key] ?? MESSAGES.en[key] ?? key;
      if (vars) {
        for (const [k, v] of Object.entries(vars)) {
          text = text.replace(new RegExp(`\\{${k}\\}`, "g"), String(v));
        }
      }
      return text;
    },
    [locale],
  );

  const value = useMemo(() => ({ locale, speechLang, setLocale, t }), [locale, speechLang, setLocale, t]);
  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>;
}

export function useLocale(): LocaleContextValue {
  const ctx = useContext(LocaleContext);
  if (!ctx) {
    return {
      locale: "en",
      speechLang: "en-IN",
      setLocale: () => undefined,
      t: (key, vars) => {
        let text: string = MESSAGES.en[key] ?? key;
        if (vars) {
          for (const [k, v] of Object.entries(vars)) {
            text = text.replace(new RegExp(`\\{${k}\\}`, "g"), String(v));
          }
        }
        return text;
      },
    };
  }
  return ctx;
}
