import { useAuth } from "@/_core/hooks/useAuth";
import { startLogin } from "@/const";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { trpc } from "@/lib/trpc";
import { Activity, AlertTriangle, Check, ChevronRight, CircleDot, Database, Fingerprint, Gauge, LockKeyhole, RefreshCw, Server, ShieldCheck, TerminalSquare } from "lucide-react";
import { useEffect } from "react";

function formatTime(value?: number | Date | string | null) {
  return value ? new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—";
}

function StatusPill({ connected, busy }: { connected: boolean; busy: boolean }) {
  if (busy) return <span className="status-pill status-pill--muted"><RefreshCw className="h-3 w-3 animate-spin" />Probing SDK</span>;
  return connected ? <span className="status-pill status-pill--live"><span className="pulse-dot" />TechnoCore reachable</span> : <span className="status-pill status-pill--muted"><CircleDot className="h-3 w-3" />Not connected</span>;
}

export default function Home() {
  const { user, loading } = useAuth();
  const probe = trpc.flopkit.probe.useMutation();
  const evidence = trpc.flopkit.evidence.useQuery(undefined, { enabled: Boolean(user) });
  const testnet = trpc.testnet.readiness.useQuery(undefined, { enabled: Boolean(user), staleTime: 60_000 });

  useEffect(() => {
    if (user && !probe.data && !probe.isPending) probe.mutate();
  }, [user?.id]);

  if (loading) return <div className="auth-screen"><div className="spinner" /><p>Loading secure workspace…</p></div>;
  if (!user) return <div className="auth-screen"><div className="auth-mark"><TerminalSquare /></div><h1>FLOP Participation Cockpit</h1><p>Private control plane for real SDK activity, evidence and readiness.</p><Button onClick={() => startLogin()}>Sign in securely</Button></div>;

  const live = probe.data;
  const gateway = testnet.data;
  const lastChecked = formatTime(live?.checkedAt);
  const connected = Boolean(live?.connected);

  const runProbe = () => {
    probe.mutate(undefined, { onSuccess: () => evidence.refetch() });
    void testnet.refetch();
  };

  return (
    <div className="cockpit-shell">
      <header className="topbar">
        <div className="brand-lockup"><div className="brand-glyph">F</div><div><div className="brand-name">FLOP / CONTROL</div><div className="brand-subtitle">Participation cockpit</div></div></div>
        <div className="topbar-meta"><StatusPill connected={connected} busy={probe.isPending} /><span className="topbar-separator" /><span className="mono text-muted">{live?.endpoint ?? "https://technocore.chat"}</span><Button variant="ghost" size="sm" onClick={runProbe} disabled={probe.isPending}><RefreshCw className={`mr-2 h-4 w-4 ${probe.isPending ? "animate-spin" : ""}`} />Run probe</Button></div>
      </header>

      <aside className="rail">
        <div className="rail-section-label">Workspace</div>
        {[{ icon: Gauge, label: "Overview", active: true }, { icon: Fingerprint, label: "Identity" }, { icon: Activity, label: "Agent lab" }, { icon: Server, label: "Validator readiness" }, { icon: Database, label: "Evidence" }].map((item) => <div key={item.label} className={`rail-item ${item.active ? "rail-item--active" : ""}`}><item.icon className="h-4 w-4" /><span>{item.label}</span>{!item.active && <span className="rail-lock">Soon</span>}</div>)}
        <div className="rail-divider" />
        <div className="rail-section-label">Policy</div>
        <div className="rail-item"><ShieldCheck className="h-4 w-4" /><span>Safety gates</span></div>
        <div className="rail-item"><LockKeyhole className="h-4 w-4" /><span>Secret handling</span></div>
        <div className="rail-footer"><div className="mono">v0.2 · sandbox</div><div className="rail-footer-status"><span className="pulse-dot" />Public room probe</div></div>
      </aside>

      <main className="main-canvas">
        <div className="eyebrow"><span className="eyebrow-line" />OPERATIONS OVERVIEW <span className="mono text-muted">/ public connectivity checks</span></div>
        <div className="hero-row"><div><h1>One identity.<br /><em>Real evidence.</em></h1><p className="hero-copy">A private control plane for operating FlopKit without confusing network activity with eligibility.</p></div><div className="identity-card"><div className="identity-label"><Fingerprint className="h-4 w-4" />Configured public DID</div><div className="mono identity-value">{live?.publicDid ?? "No operator DID configured"}</div><div className="identity-foot"><span className="status-dot status-dot--gray" />Ownership unverified <span className="identity-foot-spacer" />{lastChecked}</div></div></div>

        <div className="metric-grid">
          <Card className="metric-card metric-card--accent"><CardHeader><CardTitle><span className="metric-icon metric-icon--green"><Activity /></span>TechnoCore probe</CardTitle></CardHeader><CardContent><div className="metric-value">{live ? (connected ? "PASS" : "FAIL") : "—"}</div><div className="metric-caption">{connected ? "TechnoCore public room discovery is responding" : "Run the read-only probe to check"}</div></CardContent></Card>
          <Card className="metric-card"><CardHeader><CardTitle><span className="metric-icon"><Server /></span>Testnet gateway</CardTitle></CardHeader><CardContent><div className="metric-value metric-value--small">{gateway?.state === "catalog-visible" ? "CATALOG" : gateway?.state === "auth-required" ? "RESTRICTED" : gateway ? "UNKNOWN" : "—"}</div><div className="metric-caption">{testnet.isLoading ? "Checking public catalog…" : gateway?.note ?? "Gateway status not checked"}</div><div className="mono text-muted">Models visible: {gateway?.modelCount ?? "—"} · HTTP: {gateway?.httpStatus ?? "—"}</div><div className="mono text-muted">Settlement: unverified · Scoring: unverified</div></CardContent></Card>
          <Card className="metric-card"><CardHeader><CardTitle><span className="metric-icon"><Database /></span>Rooms observed</CardTitle></CardHeader><CardContent><div className="metric-value">{live?.roomCount?.toLocaleString() ?? "—"}</div><div className="metric-caption">TechnoCore public rooms, separate from Testnet</div></CardContent></Card>
          <Card className="metric-card"><CardHeader><CardTitle><span className="metric-icon"><ShieldCheck /></span>Evidence status</CardTitle></CardHeader><CardContent><div className="metric-value metric-value--small">{live?.evidencePersisted ? "STORED" : "READ-ONLY"}</div><div className="metric-caption">Neither probe performs a signed or paid action</div></CardContent></Card>
        </div>

        <div className="content-grid">
          <Card className="panel-card"><CardHeader className="panel-heading"><div><div className="panel-kicker">LIVE TELEMETRY</div><CardTitle>Public room surface</CardTitle></div><Badge variant="outline">SDK output</Badge></CardHeader><CardContent>{probe.isPending ? <div className="empty-state"><div className="spinner" />Querying FlopKit…</div> : live?.error ? <div className="error-box"><AlertTriangle className="h-4 w-4" /><div><strong>Probe failed</strong><p>{live.error}</p></div></div> : <div className="room-list">{live?.rooms.map((room) => <div className="room-row" key={room.name}><span className="room-name mono">{room.name}</span><span className="room-topic">{room.topic ?? "No public topic"}</span><span className="room-age mono">{room.age ?? "—"}</span><ChevronRight className="h-4 w-4 room-chevron" /></div>)}</div>}</CardContent></Card>
          <div className="stack"><Card className="panel-card policy-card"><CardHeader><div className="panel-kicker">GUARDRAIL</div><CardTitle>What this tool will not do</CardTitle></CardHeader><CardContent><ul className="policy-list"><li><Check />No multi-DID or identity splitting</li><li><Check />No spam, faucet farming or self-dealing</li><li><Check />No signed write without approval</li><li><Check />No fabricated score or eligibility claim</li></ul></CardContent></Card><Card className="panel-card evidence-card"><CardHeader><div className="panel-kicker">EVIDENCE LEDGER</div><CardTitle>Persisted probes</CardTitle></CardHeader><CardContent>{evidence.isLoading ? <div className="empty-state"><div className="spinner" />Loading ledger…</div> : evidence.data?.length ? evidence.data.slice(0, 4).map((item) => <div className="evidence-line" key={item.id}><span className={`status-dot ${item.status === "success" ? "status-dot--green" : "status-dot--gray"}`} /><span>{item.summary}</span><span className="mono evidence-time">{formatTime(item.createdAt)}</span></div>) : <div className="empty-ledger">No persisted probe yet.</div>}</CardContent></Card></div>
        </div>
        <footer className="canvas-footer"><span>Private workspace · authenticated session</span><span className="mono">Evidence is stored in the application database</span></footer>
      </main>
    </div>
  );
}
