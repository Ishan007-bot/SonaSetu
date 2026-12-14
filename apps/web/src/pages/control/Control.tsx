// Control Room (/control, the jury screen; build.md 8 layout, 8.1 motion, 12 demo-safe toggle).
// Left: the agent trace. Centre: the order map and the messages the agents queued. Right: the ledger chain with
// the tamper demo, and the KPIs on top. Everything moves on Server-Sent Events from the API, so an issue on the
// phone shows up here as it happens: the Order Agent's run, each tool call, the challan, the karigar's message.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import CountUp from "../../components/bits/CountUp";
import ShinyText from "../../components/bits/ShinyText";
import { Icon } from "../../components/Icon";
import { api, control, type ControlSnapshot } from "../../lib/api";
import { useSession } from "../../lib/session";
import { VantaBg } from "../../motion/VantaFog";
import { Metrics } from "./Metrics";
import { Chain } from "./Chain";
import { OrderMap } from "./OrderMap";
import { Trace } from "./Trace";
import { useControlRoom, type Live } from "./useControlRoom";

const ADMIN = "sonasetu.admin";
const LANG: Record<string, string> = { hi: "Hindi", bn: "Bengali", kn: "Kannada", ta: "Tamil", en: "English" };

function LiveDot({ live }: { live: Live }) {
  const map = { live: ["bg-ok", "Live"], connecting: ["bg-warn", "Connecting"], lost: ["bg-bad", "Stream lost"] } as const;
  const [dot, label] = map[live];
  return (
    <span className="chip bg-white/10 text-cream" data-testid="live" data-state={live}>
      <span className="relative flex size-2.5">
        {live === "live" && <span className="absolute inline-flex size-full animate-ping rounded-full bg-ok opacity-70" />}
        <span className={`relative inline-flex size-2.5 rounded-full ${dot}`} />
      </span>
      {label}
    </span>
  );
}

function Kpis({ k }: { k: ControlSnapshot["kpis"] }) {
  const cards = [
    { label: "Gold out with karigars", value: k.gold_out_fine_g, unit: "g fine", decimals: 3, icon: "scale" as const },
    { label: "Unexplained loss this month", value: k.unexplained_loss_month_g, unit: `g · ${k.orders_returned_month} returned`, decimals: 3, icon: "flame" as const },
    { label: "Median days to payment", value: k.median_days_to_payment, unit: "days (settlement, M11)", decimals: 0, icon: "rupee" as const },
    { label: "Open disputes", value: k.open_disputes, unit: "last 30 days", decimals: 0, icon: "alert" as const },
  ];
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="kpis">
      {cards.map((c) => (
        <div key={c.label} className="kpi rounded-3xl bg-ink/80 p-4 text-cream ring-1 ring-white/10 backdrop-blur">
          <div className="flex items-center gap-2 text-sm text-cream/65"><Icon name={c.icon} className="size-4 text-gold" />{c.label}</div>
          <p className="num mt-1 font-display text-3xl text-gold-soft lg:text-4xl">
            {c.value == null ? "—" : <CountUp to={c.value} decimals={c.decimals} duration={1.2} trigger="load" />}
          </p>
          <p className="text-xs text-cream/50">{c.unit}</p>
        </div>
      ))}
    </div>
  );
}

function Messages({ items }: { items: ControlSnapshot["messages"] }) {
  const ref = useRef<HTMLDivElement>(null);
  const top = items[0]?.id;
  useGSAP(() => {
    if (!top) return;
    gsap.fromTo(".msg:first-child", { y: -14, autoAlpha: 0, scale: 0.97 }, { y: 0, autoAlpha: 1, scale: 1, duration: 0.6, ease: "back.out(1.7)" });
  }, { scope: ref, dependencies: [top] });
  return (
    <section ref={ref} className="grid min-w-0 content-start gap-3 rounded-3xl bg-ink/85 p-4 text-cream ring-1 ring-white/10 backdrop-blur lg:p-5" data-testid="messages">
      <header className="flex items-center gap-2">
        <Icon name="phone" className="size-5 text-gold" />
        <h2 className="text-xl text-cream">Messages queued</h2>
        <span className="ml-auto hidden text-xs text-cream/50 sm:inline">delivered by the WhatsApp simulator (M8)</span>
      </header>
      {items.length === 0 && <p className="text-cream/60">No messages yet.</p>}
      <div className="grid gap-2">
        {items.slice(0, 5).map((m) => (
          <div key={m.id} className="msg grid gap-1 rounded-2xl rounded-tl-sm bg-[#1f3b2c] px-3 py-2 text-[#e6f6ea]">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs whitespace-nowrap text-[#9fd6b0]">
              <span className="num">{m.order_code}</span>
              <span>to {m.to}</span>
              <span>· {LANG[m.language] ?? m.language}{m.voice ? " · voice" : ""}</span>
              <span className="ml-auto hidden sm:inline">{m.template.replace("_", " ")}</span>
            </div>
            <p className="text-[15px] leading-snug" lang={m.language}>{m.text}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function AdminBar({ snap, adminKey, setAdminKey }: { snap: ControlSnapshot; adminKey: string | null; setAdminKey: (k: string | null) => void }) {
  const [typing, setTyping] = useState("");
  const [open, setOpen] = useState(false);
  const mode = useMutation({ mutationFn: (m: string) => control.setMode(adminKey!, m) });
  if (!adminKey) {
    return open ? (
      <form className="flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); sessionStorage.setItem(ADMIN, typing); setAdminKey(typing); }}>
        <input type="password" value={typing} onChange={(e) => setTyping(e.target.value)} placeholder="ADMIN_KEY from .env" aria-label="Admin key"
          className="h-10 w-48 rounded-xl bg-white/10 px-3 text-cream placeholder:text-cream/40" />
        <button className="btn h-10 bg-gold px-3 text-ink">Unlock</button>
      </form>
    ) : (
      <button className="chip bg-white/10 text-cream hover:bg-white/20" onClick={() => setOpen(true)}><Icon name="lock" className="size-4" />Admin</button>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs text-cream/55">Demo-safe mode</span>
      <div className="flex rounded-full bg-white/10 p-1" role="tablist">
        {(["auto", "fallback", "replay", "off"] as const).map((m) => (
          <button key={m} role="tab" aria-selected={snap.mode === m} disabled={mode.isPending}
            onClick={() => mode.mutate(m)} data-testid={`mode-${m}`}
            className={`rounded-full px-3 py-1 text-sm font-semibold transition ${snap.mode === m ? "bg-gold text-ink" : "text-cream/75 hover:text-cream"}`}>
            {m === "fallback" ? "rules only" : m}
          </button>
        ))}
      </div>
      {mode.isError && <span className="text-xs text-[#ff9b8f]">{(mode.error as Error).message}</span>}
      <button className="text-xs text-cream/50 underline" onClick={() => { sessionStorage.removeItem(ADMIN); setAdminKey(null); }}>Lock</button>
    </div>
  );
}

function DemoIssue({ shopId, orders }: { shopId: string; orders: ControlSnapshot["orders"] }) {
  const drafts = orders.filter((o) => o.status === "draft");
  const [code, setCode] = useState("");
  const [grams, setGrams] = useState("12.345");
  const chosen = code || drafts[0]?.code || "";
  const issue = useMutation({
    mutationFn: async () => {
      const o = await api.order(chosen);
      const mg = Math.round(parseFloat(grams) * 1000);
      return api.issue(chosen, { client_uuid: crypto.randomUUID(), client_created_at: new Date().toISOString(), gross_mg: mg,
        purity_ppt: 916, photo_id: null, qr_token_seen: o.qr_token });
    },
  });
  if (!drafts.length) return null;
  return (
    <form className="flex flex-wrap items-end gap-2 rounded-2xl bg-black/30 p-3 ring-1 ring-white/10" data-testid="demo-issue"
      onSubmit={(e) => { e.preventDefault(); issue.mutate(); }} aria-label={`Issue gold for ${shopId}`}>
      <label className="grid gap-1 text-xs text-cream/60">Draft order
        <select value={chosen} onChange={(e) => setCode(e.target.value)} className="h-10 rounded-xl bg-white/10 px-2 text-cream">
          {drafts.map((o) => <option key={o.code} value={o.code} className="text-ink">{o.code} · {o.karigar ?? "—"}</option>)}
        </select>
      </label>
      <label className="grid gap-1 text-xs text-cream/60">Weight (g, 916)
        <input value={grams} onChange={(e) => setGrams(e.target.value)} inputMode="decimal" className="num h-10 w-28 rounded-xl bg-white/10 px-2 text-cream" />
      </label>
      <button className="btn-gold h-10 px-4" disabled={issue.isPending || !(parseFloat(grams) > 0)} data-testid="demo-issue-go">
        <Icon name="scale" className="size-4" /> {issue.isPending ? "Sealing…" : "Issue gold"}
      </button>
      {issue.isError && <span className="w-full text-xs text-[#ff9b8f]">{(issue.error as Error).message}</span>}
      {issue.isSuccess && <span className="w-full text-xs text-[#9be3b6]">Sealed {issue.data.order_code} as #{issue.data.entry.seq}. Watch the agent.</span>}
    </form>
  );
}

function ShopPicker() {
  const shops = useQuery({ queryKey: ["shops"], queryFn: api.shops });
  return (
    <div className="grid min-h-dvh place-items-center bg-ink p-6 text-cream">
      <div className="grid w-full max-w-md gap-3">
        <h1 className="font-display text-4xl text-gold-soft">Control Room</h1>
        <p className="text-cream/70">Choose the shop to watch.</p>
        {(shops.data ?? []).map((s) => (
          <Link key={s.id} to={`/control?shop=${s.id}`} className="rounded-2xl bg-white/5 p-4 ring-1 ring-white/10 hover:bg-white/10" data-testid="control-shop">{s.name}</Link>
        ))}
      </div>
    </div>
  );
}

export default function Control() {
  const [params] = useSearchParams();
  const session = useSession();
  const shopId = params.get("shop") ?? session?.shopId ?? null;
  const { snap, live } = useControlRoom(shopId);
  const [tab, setTab] = useState<"live" | "metrics">(() => (params.get("tab") === "metrics" ? "metrics" : "live"));
  const [adminKey, setAdminKey] = useState<string | null>(() => sessionStorage.getItem(ADMIN));
  const root = useRef<HTMLDivElement>(null);
  const s = snap.data;
  const busy = useMemo(() => new Set((s?.runs ?? []).filter((r) => r.status === "running" && r.order_code).map((r) => r.order_code!)), [s?.runs]);
  const shopName = useQuery({ queryKey: ["shops"], queryFn: api.shops, enabled: !!shopId }).data?.find((x) => x.id === shopId)?.name;

  useGSAP(() => {
    if (!s) return;
    gsap.from(".kpi", { y: 18, autoAlpha: 0, stagger: 0.08, duration: 0.6, ease: "power2.out" });
  }, { scope: root, dependencies: [!!s] });

  if (!shopId) return <ShopPicker />;
  const lyzrOn = s?.lyzr.key && s.lyzr.agents.order && s.mode !== "fallback";
  return (
    <div ref={root} className="relative min-h-dvh overflow-x-clip bg-ink text-cream" data-testid="control-room">
      <VantaBg kind="net" className="pointer-events-none !fixed inset-0 opacity-70" />
      <div className="relative mx-auto grid max-w-[1680px] gap-4 p-3 sm:p-5">
        <header className="flex flex-wrap items-center gap-3 rounded-3xl bg-ink/75 p-4 ring-1 ring-white/10 backdrop-blur">
          <Link to="/j" className="grid size-11 place-items-center rounded-2xl bg-gold text-ink" aria-label="Back to the app"><Icon name="back" className="size-5" /></Link>
          <div className="min-w-0">
            <h1 className="font-display text-3xl leading-none text-gold-soft lg:text-4xl">
              <ShinyText text="Control Room" color="#f1d9a6" shineColor="#ffffff" speed={4} />
            </h1>
            <p className="mt-1 truncate text-sm text-cream/60">{shopName ?? "…"}</p>
          </div>
          <LiveDot live={live} />
          <div className="flex rounded-full bg-white/10 p-1" role="tablist">
            {(["live", "metrics"] as const).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} data-testid={`tab-${t}`}
                className={`rounded-full px-4 py-1.5 text-sm font-semibold ${tab === t ? "bg-gold text-ink" : "text-cream/70 hover:text-cream"}`}>
                {t === "live" ? "Live" : "Metrics"}
              </button>
            ))}
          </div>
          {s && (
            <span className={`chip ${lyzrOn && s.mode !== "replay" ? "bg-ok/25 text-[#9be3b6]" : s.mode === "replay" ? "bg-white/10 text-cream/80" : "bg-warn/30 text-[#ffcf86]"}`} data-testid="brain">
              {s.mode === "replay" ? `Replay · ${s.lyzr.replay_recorded.order ?? 0} recorded` : lyzrOn ? "Lyzr agents on" : "Rules only (no Lyzr)"}
            </span>
          )}
          <div className="ml-auto">{s && <AdminBar snap={s} adminKey={adminKey} setAdminKey={setAdminKey} />}</div>
          {s && <div className="w-full"><DemoIssue shopId={shopId} orders={s.orders} /></div>}
        </header>

        {snap.isError && <p className="rounded-2xl bg-bad/20 p-4 text-[#ffb3aa]">Could not load the Control Room: {(snap.error as Error).message}</p>}
        {!s && !snap.isError && <p className="p-6 text-cream/60">Loading…</p>}
        {tab === "metrics" && <Metrics />}
        {s && tab === "live" && (
          <>
            <Kpis k={s.kpis} />
            <div className="grid min-w-0 items-start gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,0.85fr)]">
              <Trace runs={s.runs} />
              <div className="grid min-w-0 content-start gap-4">
                <OrderMap orders={s.orders} busy={busy} />
                <Messages items={s.messages} />
              </div>
              <Chain shopId={shopId} chain={s.chain} verify={s.verify} adminKey={adminKey} />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
