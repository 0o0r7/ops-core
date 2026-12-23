import { useCallback, useEffect, useState } from "react";
import { Activity, BookOpen, CircleHelp, Coins, Fingerprint, RefreshCw, ShieldCheck } from "lucide-react";

const REPOSITORY = "https://github.com/0o0r7/ops-core";
const CONTENTS_API = "https://api.github.com/repos/0o0r7/ops-core/contents";
const DID = "did:key:z6Mkh2U8fX8i9FKpVurHKsSW62eziDJZFycBLM9UEDUprQU3";

type Entry = { title: string; url: string; note: string };
type DashboardData = { date: string; entries: Entry[] };

type VoucherStatus = {
  checkedAt: number;
  settledSpendFlop: string | null;
  settledChannels: number | null;
  openChannels: number | null;
  minimumRefillSpendFlop: string | null;
  refillEligible: boolean | null;
  refillFlop: number | null;
  rolling24HourCapFlop: number | null;
  queue: { waiting: number | null; capacity: number | null; accepting: boolean | null };
  pendingGrants: number | null;
  signingHeld: boolean | null;
  notes: string[];
};

type VoucherRow = { label: string; value: string; hint: string };

const UNKNOWN = "Unknown";

function voucherRows(status: VoucherStatus): VoucherRow[] {
  return [
    {
      label: "Settled inference spend",
      value: status.settledSpendFlop === null ? UNKNOWN : `${status.settledSpendFlop} FLOP`,
      hint: status.minimumRefillSpendFlop === null
        ? "Refill minimum not published"
        : `Refill minimum ${status.minimumRefillSpendFlop} FLOP · ${status.settledChannels ?? "?"} settled channel(s)`,
    },
    {
      label: "Refill eligibility",
      value: status.refillEligible === null
        ? UNKNOWN : status.refillEligible ? "Eligible" : "Spend more",
      hint: status.refillFlop === null
        ? "Grant size not published" : `Next grant ${status.refillFlop} FLOP`,
    },
    {
      label: "Rolling 24h cap",
      value: status.rolling24HourCapFlop === null ? UNKNOWN : `${status.rolling24HourCapFlop} FLOP`,
      hint: "Per-wallet usage is not published by the faucet",
    },
    {
      label: "Agent queue",
      value: status.queue.waiting === null
        ? UNKNOWN : `${status.queue.waiting} / ${status.queue.capacity ?? "?"}`,
      hint: status.queue.accepting === null
        ? "Accepting state unknown"
        : status.queue.accepting ? "Accepting claims" : "Not accepting claims",
    },
    {
      label: "Pending grants",
      value: status.pendingGrants === null ? UNKNOWN : String(status.pendingGrants),
      hint: "Faucet-wide backlog, not our queue position",
    },
    {
      label: "Signing",
      value: status.signingHeld === null ? UNKNOWN : status.signingHeld ? "Held" : "Open",
      hint: status.openChannels === null
        ? "Open channels unknown" : `${status.openChannels} open channel(s) on our agent`,
    },
  ];
}

function parseDailyIndex(markdown: string): DashboardData {
  const date = markdown.match(/^# FLOP source update — (.+)$/m)?.[1] ?? "Date unavailable";
  const entries: Entry[] = [];
  const sections = markdown.split(/^## /m).slice(1);
  for (const section of sections) {
    const lines = section.split("\n");
    const title = lines[0]?.trim() || "Official source";
    const url = lines.find((line) => line.startsWith("Source: "))?.slice(8).trim();
    const note = lines.find((line) => line.startsWith("- "))?.slice(2).trim() ?? "No source summary published.";
    if (url && /^https:\/\//.test(url)) entries.push({ title, url, note });
  }
  return { date, entries };
}

export default function PublicDashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [voucher, setVoucher] = useState<VoucherStatus | null>(null);
  const [voucherError, setVoucherError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const listing = await fetch(`${CONTENTS_API}/knowledge/daily?ref=main`, {
        headers: { Accept: "application/vnd.github+json" },
      });
      if (!listing.ok) throw new Error(`GitHub returned ${listing.status}`);
      const files = (await listing.json()) as Array<{ name: string; download_url: string }>;
      const latest = files
        .filter((file) => /^\d{4}-\d{2}-\d{2}\.md$/.test(file.name))
        .sort((a, b) => b.name.localeCompare(a.name))[0];
      if (!latest) throw new Error("No dated source index is published yet");
      const response = await fetch(latest.download_url);
      if (!response.ok) throw new Error(`Source index returned ${response.status}`);
      setData(parseDailyIndex(await response.text()));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Public repository data is unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadVoucher = useCallback(async () => {
    setVoucherError("");
    try {
      const response = await fetch("/api/voucher-status", { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error(`Voucher status returned ${response.status}`);
      setVoucher((await response.json()) as VoucherStatus);
    } catch (cause) {
      setVoucherError(cause instanceof Error ? cause.message : "Voucher status is unavailable");
    }
  }, []);

  const refresh = useCallback(() => {
    void load();
    void loadVoucher();
  }, [load, loadVoucher]);

  useEffect(() => { refresh(); }, [refresh]);

  return (
    <div className="public-dashboard">
      <header className="public-topbar">
        <a className="public-brand" href={REPOSITORY}>
          <span className="public-brand-mark">F</span>
          <span><strong>FLOP / OPS CORE</strong><small>Public status · read only</small></span>
        </a>
        <div className="public-top-actions">
          <span className="public-state"><span /> Public data only</span>
          <button type="button" className="public-refresh" onClick={refresh} disabled={loading}>
            <RefreshCw size={15} className={loading ? "spin" : ""} /> Refresh
          </button>
        </div>
      </header>

      <main className="public-main">
        <div className="public-eyebrow"><ShieldCheck size={14} /> READ-ONLY OPERATIONS OVERVIEW</div>
        <section className="public-hero">
          <div>
            <h1>Participation, <em>with evidence.</em></h1>
            <p>Public project data from the repository. Unknown values stay unknown until a sanitized status record is published.</p>
          </div>
          <a className="public-identity" href={`${REPOSITORY}/blob/main/identity/did.json`}>
            <span className="public-muted"><Fingerprint size={14} /> PUBLIC DID</span>
            <code>{DID}</code>
            <span className="public-muted">Identity document ↗</span>
          </a>
        </section>

        <section className="public-metrics" aria-label="Public operation metrics">
          {[
            { label: "Last faucet claim", value: "Not published", hint: "No sanitized public status record", icon: Activity },
            { label: "Inference spend", value: "Not published", hint: "No public spend ledger", icon: CircleHelp },
            { label: "Escrow status", value: "Not published", hint: "No public escrow evidence", icon: CircleHelp },
          ].map(({ label, value, hint, icon: Icon }) => (
            <article className="public-metric" key={label}>
              <div className="public-metric-label"><Icon size={15} />{label}</div>
              <strong>{value}</strong><small>{hint}</small>
            </article>
          ))}
        </section>

        <section className="public-voucher" aria-label="Voucher eligibility">
          <div className="public-panel-heading">
            <div>
              <div className="public-eyebrow"><Coins size={14} /> VOUCHER ELIGIBILITY</div>
              <h2>Refill readiness</h2>
            </div>
            {voucher && (
              <span className="public-date">
                {new Date(voucher.checkedAt).toISOString().replace(/\.\d{3}Z$/, "Z")}
              </span>
            )}
          </div>
          {!voucher && !voucherError && <p className="public-message">Reading public faucet and explorer status…</p>}
          {voucherError && <p className="public-message public-error">{voucherError}</p>}
          {voucher && (
            <>
              <div className="public-voucher-grid">
                {voucherRows(voucher).map((row) => (
                  <article className="public-voucher-item" key={row.label}>
                    <span className="public-muted">{row.label}</span>
                    <strong>{row.value}</strong>
                    <small>{row.hint}</small>
                  </article>
                ))}
              </div>
              <p className="public-message">{voucher.notes[0] ?? "Public sources only."}</p>
            </>
          )}
        </section>

        <section className="public-knowledge">
          <div className="public-panel-heading">
            <div><div className="public-eyebrow"><BookOpen size={14} /> KNOWLEDGE INDEX</div><h2>Latest official source review</h2></div>
            {data && <span className="public-date">{data.date} UTC</span>}
          </div>
          {loading && <p className="public-message">Loading public source index…</p>}
          {!loading && error && <p className="public-message public-error">{error}. <a href={`${REPOSITORY}/tree/main/knowledge/daily`}>Open the repository index ↗</a></p>}
          {!loading && !error && data && <div className="public-source-list">
            {data.entries.map((entry) => <article className="public-source" key={entry.title}>
              <div><h3>{entry.title}</h3><p>{entry.note}</p></div>
              <a href={entry.url} target="_blank" rel="noreferrer">Source ↗</a>
            </article>)}
          </div>}
          <footer className="public-footer"><span>Read-only · no wallet keys or client credentials</span><a href={`${REPOSITORY}/tree/main/knowledge`}>Knowledge repository ↗</a></footer>
        </section>
      </main>
    </div>
  );
}
