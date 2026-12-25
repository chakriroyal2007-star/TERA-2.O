import { Link } from "react-router-dom";
import { PageHead, Panel } from "./components";
import { OfflineGuideDownload, ReviewedVideoLibrary } from "./EmergencyCompanion";
import { PublicInformationLinks, PublicNav, useLanguage } from "./Public";

const pages = {
  "how-it-works": {
    title: "How TERA works",
    intro: "Report an emergency, confirm the details, and follow the case from a private tracking link.",
  },
  partners: {
    title: "Pilot partners",
    intro: "TERA connects a staffed dispatch desk, ambulance crews, and a receiving emergency department during a supervised pilot.",
  },
  support: {
    title: "Help with TERA",
    intro: "Find help with reporting, tracking, or account access.",
  },
  saathi: {
    title: "TERA Saathi",
    intro: "Open reviewed educational resources below. For guidance connected to your case, launch Saathi from private tracking.",
  },
  privacy: {
    title: "Privacy in TERA",
    intro: "These are the privacy controls available in the current pilot preview.",
  },
  terms: {
    title: "Pilot terms of use",
    intro: "TERA reporting and tracking support supervised emergency coordination where a pilot is active.",
  },
} as const;

export type InformationPage = keyof typeof pages;

export function PublicInformation({ page }: { page: InformationPage }) {
  const { title, intro } = pages[page];
  const { lang } = useLanguage();
  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="TERA" title={title}>{intro}</PageHead>
        {page === "how-it-works" && (
          <Panel title="From reporting to response">
            <ol>
              <li><Link to="/report/voice">Speak your report</Link>, <Link to="/report/manual">enter it manually</Link>, or use <Link to="/report/sos">Quick SOS</Link>. Mark where help is needed and review the details.</li>
              <li>Save the case number and private tracking link after TERA confirms receipt. Dispatch assesses verified cases and coordinates available assistance.</li>
              <li><Link to="/track">Follow your case</Link> for ambulance and hospital milestones. Use private tracking to send new details, request cancellation, or download the incident summary.</li>
            </ol>
          </Panel>
        )}
        {page === "partners" && (
          <Panel title="Before activating a pilot">
            <ul>
              <li>Assign a staffed dispatch desk with clear service coverage and operating hours.</li>
              <li>Verify ambulance crews, vehicle readiness, GPS permissions, and the hospital receiving entrance.</li>
              <li>Run supervised drills for assignment, hospital acceptance, handover, connectivity loss, and recovery. The partner control desk retains dispatch authority.</li>
            </ul>
            <Link to="/login">Sign in to the partner workspace</Link>
          </Panel>
        )}
        {page === "support" && (
          <Panel title="Get back to your case">
            <ul>
              <li><Link to="/track">Track or recover a case</Link>. Recovery works for cases already saved to a verified account.</li>
              <li>If voice entry is unavailable, <Link to="/report/voice">type or paste details in the voice form</Link> or <Link to="/report/manual">use manual reporting</Link>.</li>
              <li><Link to="/forgot-password">Recover a password</Link> or <Link to="/verify">verify your email</Link>.</li>
            </ul>
          </Panel>
        )}
        {page === "saathi" && (
          <Panel title="Reviewed resources">
            <ReviewedVideoLibrary key={lang} language={lang} />
            <OfflineGuideDownload />
            <p><Link to="/track">Open private tracking</Link> to start the case companion.</p>
          </Panel>
        )}
        {page === "privacy" && (
          <Panel title="Report and tracking controls">
            <ul>
              <li>Reports can be submitted without an account. Contact details and evidence are optional.</li>
              <li>TERA asks for browser GPS permission. Confirm whether your position is the incident location or a separate crew meeting point before sharing it.</li>
              <li>Keep full-access links private. You can replace a link, save a case to a verified account, or create a revocable 24-hour status-only link for someone you trust.</li>
            </ul>
            <Link to="/track">Manage tracking access</Link>
          </Panel>
        )}
        {page === "terms" && (
          <Panel title="Using the pilot">
            <ul>
              <li>Report actual emergencies with the details you know. Use a case's private tracking page to add corrections or request cancellation.</li>
              <li>Report receipt confirms the case is recorded. The tracking timeline shows when dispatch assigns assistance and when a crew starts travelling.</li>
              <li>Use <Link to="/saathi">TERA Saathi</Link> as educational support and follow instructions from emergency personnel.</li>
            </ul>
          </Panel>
        )}
        <div className="deployment-note">
          Immediate emergency in India? <a href="tel:112">Call 112</a>.{" "}
          <a href="https://www.mha.gov.in/emergency-response-support-system-erss">About the national emergency number</a>.
        </div>
        <PublicInformationLinks />
      </main>
    </>
  );
}
