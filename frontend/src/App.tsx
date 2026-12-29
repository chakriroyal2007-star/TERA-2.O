import { SafetyCheckIns, SafetyContact } from "./SafetyCheckIn";
import { HazardDesk, ReportHazard, TrackHazard } from "./RoadHazards";
import { OperatorDeskDuty } from "./OperatorDeskDuty";
import { CaseEmergencyContacts } from "./CaseEmergencyContacts";
import { CitizenEmergencyProfile } from "./CitizenEmergencyProfile";
import { CitizenComplaints, AdminComplaints } from "./ServiceComplaints";
import { CitizenHome, CitizenIncidents, CitizenProfile } from "./CitizenWorkspace";
import { PublicInformation, type InformationPage } from "./PublicInformation";
import { SharedTrackingPage } from "./TrackingShare";
import { ClinicalVideoReviews } from "./ClinicalVideoReviews";
import { WomensSafety } from "./WomensSafety";
import { Awareness } from "./Awareness";
import { GameStudio } from "./GameStudio";
import { SosReport } from "./SosReport";
import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useLocation,
} from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  LayoutDashboard,
  Radio,
  HeartPulse,
  Truck,
  ChartNoAxesCombined,
  Users as UsersIcon,
  Settings,
  ShieldCheck,
  ClipboardList,
  LogOut,
  Menu,
  Bell,
  ArrowUpRight,
  Database,
} from "lucide-react";
import { api, ApiError, User, queryClient, label } from "./api";
import { Landing, ReportPage, TrackPage, Brand, PublicNav } from "./Public";
import { IntakeNotice, PracticeReport, usePublicIntake } from "./PublicIntake";
import { Login, GoogleOnboarding } from "./Auth";
import { Empty, ErrorBox, Loading } from "./components";

const IncidentList = lazy(() => import("./Operations").then((module) => ({ default: module.IncidentList })));
const IncidentDetail = lazy(() => import("./Operations").then((module) => ({ default: module.IncidentDetail })));
const Missions = lazy(() => import("./Operations").then((module) => ({ default: module.Missions })));
const Hospitals = lazy(() => import("./Operations").then((module) => ({ default: module.Hospitals })));

const Analytics = lazy(() => import("./Management").then((module) => ({ default: module.Analytics })));
const Resources = lazy(() => import("./Management").then((module) => ({ default: module.Resources })));
const Users = lazy(() => import("./Management").then((module) => ({ default: module.Users })));
const Audit = lazy(() => import("./Management").then((module) => ({ default: module.Audit })));
const Account = lazy(() => import("./Management").then((module) => ({ default: module.Account })));
const System = lazy(() => import("./Management").then((module) => ({ default: module.System })));

const DbmsStudio = import.meta.env.VITE_DEMO_MODE === "true"
  ? lazy(() => import("./dbms/DbmsStudio").then((module) => ({ default: module.DbmsStudio })))
  : null;

const roleHome: Record<string, string> = {
  citizen: "/app/citizen",
  responder: "/app/missions",
  hospital: "/app/hospitals",
  analyst: "/app/analytics",
};

function Shell() {
  const q = useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("/auth/me"),
    retry: false,
  });
  const nav = useNavigate();
  const routeLocation = useLocation();
  const [open, setOpen] = useState(false);
  const [connection, setConnection] = useState("Connecting");
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (!q.data || q.data.role === "citizen") return;
    let socket: WebSocket | undefined;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let pollTimer: ReturnType<typeof setInterval> | undefined;
    let socketTimer: ReturnType<typeof setTimeout> | undefined;
    let stopped = false;
    let cursor = 0;
    let delay = 1000;

    const refreshWorkspace = () => queryClient.invalidateQueries({
      predicate: (query) => query.queryKey[0] !== "me",
    }, { cancelRefetch: false });

    const startPolling = () => {
      if (pollTimer !== undefined) return;
      setConnection("Polling for updates");
      void refreshWorkspace();
      pollTimer = setInterval(() => { void refreshWorkspace(); }, 5000);
    };

    const connect = () => {
      if (stopped) return;
      const defaultWsProto = location.protocol === "https:" ? "wss:" : "ws:";
      const wsBase = import.meta.env.VITE_WS_URL || `${defaultWsProto}//${location.host}/api/v1/ws`;
      const current = new WebSocket(`${wsBase}${wsBase.includes("?") ? "&" : "?"}after=${cursor}`);
      socket = current;
      let confirmed = false;
      const watchSocket = (timeout: number) => {
        clearTimeout(socketTimer);
        socketTimer = setTimeout(() => {
          startPolling();
          current.close();
        }, timeout);
      };
      watchSocket(8000);
      current.onmessage = (event) => {
        if (stopped) return;
        try {
          const update = JSON.parse(event.data);
          if (update?.kind !== "heartbeat" && !Number.isSafeInteger(update?.id)) return;
          watchSocket(45_000);
          if (!confirmed) {
            confirmed = true;
            delay = 1000;
            if (pollTimer !== undefined) {
              clearInterval(pollTimer);
              pollTimer = undefined;
              void refreshWorkspace();
            }
            setConnection("Updates connected");
          }
          if (Number.isSafeInteger(update.id) && update.id > cursor) {
            cursor = update.id;
            void refreshWorkspace();
          }
        } catch {
          // Ignore malformed frames and keep the last valid replay cursor.
        }
      };
      current.onclose = async (event) => {
        if (stopped) return;
        clearTimeout(socketTimer);
        startPolling();
        if (event.code === 4401) {
          try {
            await api("/auth/refresh", "POST");
          } catch {
            if (!stopped) void queryClient.invalidateQueries({ queryKey: ["me"] });
          }
        }
        if (stopped) return;
        reconnectTimer = setTimeout(connect, delay);
        delay = Math.min(delay * 2, 30000);
      };
      current.onerror = () => current.close();
    };
    connect();
    return () => {
      stopped = true;
      clearTimeout(reconnectTimer);
      clearTimeout(socketTimer);
      clearInterval(pollTimer);
      socket?.close();
    };
  }, [q.data?.id]);
  if (q.isLoading || (q.isFetching && !q.data)) return <Loading />;
  if (q.error instanceof ApiError && q.error.status === 401)
    return <Navigate to={routeLocation.pathname === "/app/citizen/check-ins" ? "/login?next=safety-check-in" : "/login"} replace />;
  if (!q.data) return <ErrorBox error={q.error} />;
  const user = q.data;
  const links = [
    {
      to: roleHome[user.role] ? "/app/incidents" : "/app",
      name: "Incident desk",
      icon: LayoutDashboard,
      roles: ["operator", "admin", "analyst", "hospital", "responder"],
    },
    {
      to: "/app/dbms",
      name: "DBMS Studio",
      icon: Database,
      roles: import.meta.env.VITE_DEMO_MODE === "true" ? ["operator", "admin", "analyst"] : [],
    },
    {
      to: "/app/missions",
      name: "Field missions",
      icon: Truck,
      roles: ["operator", "admin", "analyst", "responder"],
    },
    {
      to: "/app/hospitals",
      name: "Hospital network",
      icon: HeartPulse,
      roles: ["operator", "admin", "analyst", "hospital"],
    },
    {
      to: "/app/analytics",
      name: "Insights",
      icon: ChartNoAxesCombined,
      roles: ["operator", "admin", "analyst"],
    },
    { to: "/app/resources", name: "Resources", icon: Radio, roles: ["admin"] },
    { to: "/app/citizen", name: "Citizen workspace", icon: LayoutDashboard, roles: ["citizen"] },
    { to: "/app/citizen/incidents", name: "Saved cases", icon: ClipboardList, roles: ["citizen"] },
    { to: "/app/citizen/check-ins", name: "Safety check-ins", icon: ShieldCheck, roles: ["citizen"] },
    { to: "/app/hazards", name: "Road hazards", icon: ClipboardList, roles: ["admin", "operator"] },
    { to: "/app/citizen/complaints", name: "Service complaints", icon: ClipboardList, roles: ["citizen"] },
    { to: "/app/complaints", name: "Service complaints", icon: ClipboardList, roles: ["admin"] },
    { to: "/app/citizen/profile", name: "Profile", icon: UsersIcon, roles: ["citizen"] },
    { to: "/app/saathi-reviews", name: "Saathi video reviews", icon: ClipboardList, roles: ["admin"] },
    {
      to: "/app/users",
      name: "People & access",
      icon: UsersIcon,
      roles: ["admin"],
    },
    {
      to: "/app/audit",
      name: "Audit trail",
      icon: ClipboardList,
      roles: ["admin"],
    },
    {
      to: "/app/system",
      name: "System health",
      icon: Settings,
      roles: ["admin"],
    },
    {
      to: "/app/account",
      name: "Account security",
      icon: ShieldCheck,
      roles: [
        "citizen",
        "operator",
        "admin",
        "analyst",
        "hospital",
        "responder",
      ],
    },
  ].filter((l) => l.roles.includes(user.role));
  const authorized = (roles: string[], element: React.ReactNode) =>
    roles.includes(user.role) ? (
      element
    ) : (
      <Empty title="This area is not available to your role" />
    );
  return (
    <div className="app-shell">
      <aside className={"sidebar " + (open ? "open" : "")}>
        <Brand />
        <div className="workspace-tag">
          <span className="status-dot" />
          <div>
            Coordination workspace<small>{label(user.role)} portal</small>
          </div>
        </div>
        <div className="nav-caption">WORKSPACE</div>
        <nav aria-label="Workspace navigation">
          {links.map((l) => (
            <NavLink
              end={l.to === "/app"}
              to={l.to}
              onClick={() => setOpen(false)}
              key={l.to}
            >
              <l.icon size={18} />
              {l.name}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <Link to="/report">
            Public report form <ArrowUpRight size={15} />
          </Link>
          <div className="user-card">
            <span className="avatar">
              {user.name.slice(0, 2).toUpperCase()}
            </span>
            <div>
              <strong>{user.name}</strong>
              <small>{label(user.role)}</small>
            </div>
            <button
              aria-label="Sign out"
              onClick={async () => {
                try {
                  await api("/auth/logout", "POST");
                  queryClient.clear();
                  nav("/login");
                } catch (e) {
                  setError(e);
                }
              }}
            >
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>
      <div className="workspace-main">
        <header className="topbar">
          <button
            className="mobile-menu"
            aria-label="Toggle navigation"
            onClick={() => setOpen(!open)}
          >
            <Menu />
          </button>
          <span>
            TERA <span className="slash">/</span> Coordination platform
          </span>
          <div>
            <span
              className={
                "connection " +
                (connection === "Updates connected" ? "connected" : "")
              }
            >
              {user.role === "citizen" ? "Citizen account" : connection}
            </span>
            <Link aria-label="Account security" to="/app/account">
              <ShieldCheck size={18} />
            </Link>
          </div>
        </header>
        <main className="workspace-content">
          {user.role === "operator" && <OperatorDeskDuty key={user.id} userId={user.id} />}
          <ErrorBox error={error} />
          <Suspense fallback={<Loading />}>
          <Routes>
            <Route
              index
              element={
                roleHome[user.role] ? (
                  <Navigate to={roleHome[user.role]} replace />
                ) : (
                  <IncidentList user={user} />
                )
              }
            />
            <Route path="incidents" element={authorized(
              ["operator", "admin", "analyst", "hospital", "responder"], <IncidentList user={user} />,
            )} />
            <Route path="citizen" element={authorized(["citizen"], <CitizenHome />)} />
            <Route path="citizen/incidents" element={authorized(["citizen"], <CitizenIncidents />)} />
            <Route path="citizen/incidents/:caseId/contacts" element={authorized(["citizen"], <CaseEmergencyContacts userId={user.id} />)} />
            <Route path="citizen/check-ins" element={authorized(["citizen"], <SafetyCheckIns key={user.id} userId={user.id} />)} />
            <Route path="hazards" element={authorized(["admin", "operator"], <HazardDesk key={user.id} userId={user.id} admin={user.role === "admin"} />)} />
            <Route path="citizen/complaints" element={authorized(["citizen"], <CitizenComplaints userId={user.id} />)} />
            <Route path="complaints" element={authorized(["admin"], <AdminComplaints userId={user.id} />)} />
            <Route path="citizen/profile" element={authorized(["citizen"], <CitizenProfile user={user} />)} />
            <Route path="citizen/emergency-contacts" element={authorized(["citizen"],
              <CitizenEmergencyProfile key="contacts" section="contacts" userId={user.id} />)} />
            <Route path="citizen/health-profile" element={authorized(["citizen"],
              <CitizenEmergencyProfile key="health" section="health" userId={user.id} />)} />
            <Route
              path="incidents/:id"
              element={authorized(
                ["operator", "admin", "analyst", "responder", "hospital"],
                <IncidentDetail user={user} />,
              )}
            />
            <Route
              path="missions"
              element={authorized(
                ["operator", "admin", "analyst", "responder"],
                <Missions user={user} />,
              )}
            />
            <Route
              path="hospitals"
              element={authorized(
                ["operator", "admin", "analyst", "hospital"],
                <Hospitals user={user} />,
              )}
            />
            <Route
              path="analytics"
              element={authorized(
                ["operator", "admin", "analyst"],
                <Analytics />,
              )}
            />
            {DbmsStudio && (<Route
              path="dbms/*"
              element={authorized(
                ["operator", "admin", "analyst"],
                <DbmsStudio user={user} />,
              )}
            />)}
            <Route
              path="resources"
              element={authorized(["admin"], <Resources />)}
            />
            <Route path="saathi-reviews" element={authorized(["admin"], <ClinicalVideoReviews userId={user.id} />)} />
            <Route path="users" element={authorized(["admin"], <Users />)} />
            <Route path="audit" element={authorized(["admin"], <Audit />)} />
            <Route path="system" element={authorized(["admin"], <System />)} />
            <Route path="account" element={<Account user={user} />} />
            <Route
              path="*"
              element={
                <Empty title="Page not found">
                  <Link to="/app">Return to your workspace</Link>
                </Empty>
              }
            />
          </Routes>
          </Suspense>
        </main>
        <div className="workspace-footer">
          TERA 2.0 <span>One network. A coordinated response.</span>
        </div>
      </div>
    </div>
  );
}
export function PublicDbmsPage() {
  if (!DbmsStudio) return <Navigate to="/" replace />;
  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column", background: "#0b1916" }}>
      <PublicNav />
      <div style={{ flex: 1, padding: "1.25rem", maxWidth: "1600px", width: "100%", margin: "0 auto" }}>
        <Suspense fallback={<Loading />}><DbmsStudio /></Suspense>
      </div>
    </div>
  );
}

function EmergencyReportAccess({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const state = usePublicIntake();
  const [hasOpened, setHasOpened] = useState(false);

  useEffect(() => {
    if (state === "open") setHasOpened(true);
  }, [state]);

  const open = state === "open";
  return (
    <>
      {!open && !hasOpened && <PublicNav />}
      {!open && <section className="public-content narrow" aria-label="Emergency reporting availability">
        {!hasOpened && <h1>Emergency reporting</h1>}
        <IntakeNotice state={state} />
        {!hasOpened && <Link to="/track">Track an existing report</Link>}
        {!hasOpened && state !== "checking" && <PracticeReport key={pathname} />}
      </section>}
      {(hasOpened || open) && <fieldset disabled={!open} style={{ border: 0, margin: 0, padding: 0, minInlineSize: 0 }}>{children}</fieldset>}
    </>
  );
}

export function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/report" element={<EmergencyReportAccess><ReportPage /></EmergencyReportAccess>} />
      {(["how-it-works", "partners", "support", "saathi", "privacy", "terms"] as InformationPage[]).map((page) => (
        <Route key={page} path={`/${page}`} element={<PublicInformation page={page} />} />
      ))}
      <Route path="/awareness" element={<Awareness />} />
      <Route path="/game-studio" element={<GameStudio />} />
      <Route path="/safety" element={<WomensSafety />} />
      <Route path="/safety/contact" element={<SafetyContact />} />
      <Route path="/hazards" element={<ReportHazard />} />
      <Route path="/hazards/status" element={<TrackHazard />} />
      <Route path="/report/sos" element={<EmergencyReportAccess><SosReport /></EmergencyReportAccess>} />
      <Route path="/report/manual" element={<EmergencyReportAccess><ReportPage key="manual" initialMode="text" /></EmergencyReportAccess>} />
      <Route path="/report/voice" element={<EmergencyReportAccess><ReportPage key="voice" initialMode="voice" /></EmergencyReportAccess>} />
      <Route path="/track" element={<TrackPage />} />
      <Route path="/track/shared" element={<SharedTrackingPage />} />
      <Route path="/track/:code" element={<TrackPage />} />
      <Route path="/login" element={<Login key="login" />} />
      <Route path="/register" element={<Login key="register" initialMode="register" />} />
      <Route path="/verify" element={<Login key="verify" initialMode="verify" />} />
      <Route path="/forgot-password" element={<Login key="forgot" initialMode="forgot" />} />
      <Route path="/reset-password" element={<Login key="reset" initialMode="reset" />} />
      <Route path="/onboarding" element={<GoogleOnboarding />} />
      {import.meta.env.VITE_DEMO_MODE === "true" && <Route path="/dbms" element={<PublicDbmsPage />} />}
      {import.meta.env.VITE_DEMO_MODE === "true" && <Route path="/dbms/*" element={<PublicDbmsPage />} />}
      <Route path="/app/*" element={<Shell />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
