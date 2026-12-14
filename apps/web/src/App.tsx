import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { useSession } from "./lib/session";
import Home from "./pages/Home";
import Login from "./pages/Login";

// screens loaded on first visit (all are precached by the service worker, so they work offline)
const IssueGold = lazy(() => import("./pages/issue/IssueGold"));
const OrderCard = lazy(() => import("./pages/OrderCard"));
const Outbox = lazy(() => import("./pages/Outbox"));
const Compliance = lazy(() => import("./pages/Compliance"));
const VoiceLab = lazy(() => import("./pages/voice/VoiceLab"));
const Story = lazy(() => import("./pages/story/Story"));
const Control = lazy(() => import("./pages/control/Control"));
const KarigarSim = lazy(() => import("./pages/ksim/KarigarSim"));
const ReceiveReturn = lazy(() => import("./pages/receive/ReceiveReturn"));
const Refiner = lazy(() => import("./pages/refiner/Refiner"));
const Settlement = lazy(() => import("./pages/settle/Settlement"));
const Passport = lazy(() => import("./pages/passport/Passport"));
const Verify = lazy(() => import("./pages/passport/Verify"));

function Jeweller({ children }: { children: React.ReactNode }) {
  const session = useSession();
  if (!session) return <Navigate to="/login" replace />;
  return <AppShell><Suspense fallback={<p className="text-muted">Loading…</p>}>{children}</Suspense></AppShell>;
}

export default function App() {
  const session = useSession();
  return (
    <Routes>
      <Route path="/" element={<Suspense fallback={<div className="min-h-dvh bg-ink" />}><Story /></Suspense>} />
      <Route path="/login" element={<Login />} />
      <Route path="/control" element={<Suspense fallback={<div className="min-h-dvh bg-ink" />}><Control /></Suspense>} />
      <Route path="/k-sim" element={<Suspense fallback={<div className="min-h-dvh bg-ink" />}><KarigarSim /></Suspense>} />
      <Route path="/passport/:karigarId" element={<Suspense fallback={<div className="min-h-dvh bg-ink" />}><Passport /></Suspense>} />
      <Route path="/verify/:token" element={<Suspense fallback={<div className="min-h-dvh bg-paper" />}><Verify /></Suspense>} />
      <Route path="/refiner" element={<Suspense fallback={<div className="min-h-dvh bg-ink" />}><Refiner /></Suspense>} />
      <Route path="/j" element={<Jeweller><Home /></Jeweller>} />
      <Route path="/j/issue" element={<Jeweller><IssueGold /></Jeweller>} />
      <Route path="/j/return" element={<Jeweller><ReceiveReturn /></Jeweller>} />
      <Route path="/j/orders/:code/return" element={<Jeweller><ReceiveReturn /></Jeweller>} />
      <Route path="/j/settlements/:id" element={<Jeweller><Suspense fallback={<div className="p-6 text-muted">Loading…</div>}><Settlement /></Suspense></Jeweller>} />
      <Route path="/j/orders/:code" element={<Jeweller><OrderCard /></Jeweller>} />
      <Route path="/j/compliance" element={<Jeweller><Compliance /></Jeweller>} />
      <Route path="/j/voice" element={<Jeweller><VoiceLab /></Jeweller>} />
      <Route path="/j/outbox" element={<Jeweller><Outbox /></Jeweller>} />
      <Route path="*" element={<Navigate to={session ? "/j" : "/login"} replace />} />
    </Routes>
  );
}
