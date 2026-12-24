import { FormEvent, ReactNode, useEffect, useMemo, useState } from "react";
import { api, getToken } from "./api";
import { LangCtx, Lang, makeT, money, dateTz, useT } from "./i18n";

type User = { id: number; full_name: string; username: string; role: string; preferred_locale: Lang };
type Medicine = { id: number; sku: string; generic_name: string; brand_name: string | null; strength: string | null;
  drug_class: string; base_unit: string; stock_qty: string; stock_value: string; low_stock: boolean; reorder_level: string };
type SaleLine = { id: number; medicine: string; batch_no: string; expiry_date: string; qty: string; returned_qty: string; unit_price: string; line_total: string };
type Sale = { id: number; receipt_no: string; created_at: string; customer_name: string | null; prescriber_name: string | null;
  payment_status: string; total_amount: string; amount_paid: string; balance_due: string; lines: SaleLine[] };

const ROLE_TABS: Record<string, string[]> = {
  admin: ["dashboard", "stock", "pos", "sales", "recalls", "ops", "reports"],
  pharmacist: ["dashboard", "stock", "pos", "sales", "recalls", "ops"],
  storekeeper: ["dashboard", "stock", "recalls", "ops"],
  dispenser: ["dashboard", "stock", "pos", "sales", "ops"],
};

export default function App() {
  const [lang, setLangState] = useState<Lang>((localStorage.getItem("mt_lang") as Lang) || "sw");
  const setLang = (l: Lang) => { localStorage.setItem("mt_lang", l); setLangState(l); };
  const t = useMemo(() => makeT(lang), [lang]);
  const [user, setUser] = useState<User | null>(null);
  const [tab, setTab] = useState("dashboard");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!getToken()) { setReady(true); return; }
    api<User>("/api/v1/auth/me").then(setUser).catch(() => localStorage.removeItem("mt_token")).finally(() => setReady(true));
  }, []);

  if (!ready) return null;
  return (
    <LangCtx.Provider value={{ lang, t, setLang }}>
      {!user ? <Login onLogin={(u) => { setUser(u); setTab("dashboard"); }} /> : (
        <Shell user={user} tab={tab} setTab={setTab} onLogout={() => { localStorage.removeItem("mt_token"); setUser(null); }} />
      )}
    </LangCtx.Provider>
  );
}

function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const { t, lang, setLang } = useT();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    try {
      const r = await api<{ access_token: string; user: User }>("/api/v1/auth/login", { method: "POST", body: { username, password } });
      localStorage.setItem("mt_token", r.access_token);
      onLogin(r.user);
    } catch { setErr(t("wrongLogin")); }
  };
  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-teal-600 to-cyan-800">
      <form onSubmit={submit} className="bg-white rounded-2xl shadow-xl p-6 w-full max-w-sm space-y-4">
        <div className="flex justify-between items-center">
          <h1 className="text-2xl font-bold text-teal-700">💊 {t("appName")}</h1>
          <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="border rounded px-2 py-1 text-sm">
            <option value="sw">SW</option><option value="en">EN</option>
          </select>
        </div>
        <input className="w-full border rounded-lg p-3" placeholder={t("username")} value={username} onChange={(e) => setUsername(e.target.value)} autoFocus />
        <input className="w-full border rounded-lg p-3" type="password" placeholder={t("password")} value={password} onChange={(e) => setPassword(e.target.value)} />
        {err && <p className="text-red-600 text-sm">{err}</p>}
        <button className="w-full bg-teal-600 hover:bg-teal-700 text-white rounded-lg p-3 font-semibold">{t("signIn")}</button>
      </form>
    </div>
  );
}

function Shell({ user, tab, setTab, onLogout }: { user: User; tab: string; setTab: (s: string) => void; onLogout: () => void }) {
  const { t, lang, setLang } = useT();
  const tabs = ROLE_TABS[user.role] || [];
  const labels: Record<string, string> = { dashboard: t("dashboard"), stock: t("stock"), pos: t("pos"), sales: t("sales"),
    recalls: t("recalls"), ops: t("ops"), reports: t("reports") };
  return (
    <div className="min-h-screen">
      <header className="bg-teal-700 text-white">
        <div className="max-w-6xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-2">
          <div className="font-bold text-lg">💊 {t("appName")} <span className="text-teal-200 text-sm font-normal">· {user.full_name} ({user.role})</span></div>
          <div className="flex items-center gap-2">
            <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="text-slate-900 rounded px-2 py-1 text-sm" aria-label={t("language")}>
              <option value="sw">SW</option><option value="en">EN</option>
            </select>
            <button onClick={onLogout} className="bg-white/10 hover:bg-white/20 rounded px-3 py-1 text-sm">{t("logout")}</button>
          </div>
        </div>
        <nav className="max-w-6xl mx-auto px-4 flex gap-1 overflow-x-auto pb-2">
          {tabs.map((k) => (
            <button key={k} onClick={() => setTab(k)}
              className={`whitespace-nowrap px-3 py-2 rounded-t-lg text-sm ${tab === k ? "bg-slate-100 text-teal-800 font-semibold" : "text-teal-100 hover:bg-teal-600"}`}>
              {labels[k]}
            </button>
          ))}
        </nav>
      </header>
      <main className="max-w-6xl mx-auto p-4">
        {tab === "dashboard" && <Dashboard />}
        {tab === "stock" && <Stock user={user} />}
        {tab === "pos" && <POS />}
        {tab === "sales" && <Sales user={user} />}
        {tab === "recalls" && <Recalls user={user} />}
        {tab === "ops" && <Ops user={user} />}
        {tab === "reports" && <Reports />}
      </main>
    </div>
  );
}

function Card({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="bg-white rounded-xl shadow-sm p-4 mb-4">
      <div className="flex justify-between items-center mb-3">
        <h2 className="font-semibold text-slate-800">{title}</h2>{action}
      </div>
      {children}
    </section>
  );
}

const input = "border rounded-lg p-2 w-full text-sm";
const btn = "bg-teal-600 hover:bg-teal-700 text-white rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50";

function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);
  const reload = () => {
    setLoading(true); setErr("");
    fn().then(setData).catch((e) => setErr(e.message)).finally(() => setLoading(false));
  };
  useEffect(reload, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, err, loading, reload, setErr };
}

// ---------- Dashboard ----------
function Dashboard() {
  const { t } = useT();
  const { data, err } = useAsync(() => api<any>("/api/v1/alerts"), []);
  const { data: sum } = useAsync(() => api<any>("/api/v1/reports/summary?period=daily").catch(() => null), []);
  return (
    <>
      {err && <p className="text-red-600 mb-3">{err}</p>}
      {sum && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
          <Stat label={`${t("revenue")} (${t("daily")})`} value={money(sum.revenue)} />
          <Stat label={t("grossProfit")} value={money(sum.gross_profit)} />
          <Stat label={t("netProfit")} value={money(sum.net_profit)} />
          <Stat label={t("stockValuation")} value={money(sum.stock_value)} />
        </div>
      )}
      <Card title={`⏰ ${t("expiring")}`}>
        {data?.expiring?.length ? (
          <table className="w-full text-sm"><thead><tr className="text-left text-slate-500">
            <th>{t("medicine")}</th><th>{t("batch")}</th><th>{t("expiry")}</th><th>{t("days")}</th><th>{t("qty")}</th></tr></thead>
            <tbody>{data.expiring.map((x: any) => (
              <tr key={x.batch_id} className={`border-t ${x.level <= 30 ? "bg-red-50" : x.level <= 60 ? "bg-amber-50" : ""}`}>
                <td className="py-1">{x.medicine}</td><td>{x.batch_no}</td><td>{x.expiry_date}</td><td>{x.days_left}</td><td>{x.qty}</td>
              </tr>))}</tbody></table>
        ) : <p className="text-slate-500 text-sm">{t("none")}</p>}
      </Card>
      <Card title={`📉 ${t("lowStock")}`}>
        {data?.low_stock?.length ? (
          <ul className="text-sm list-disc pl-5">{data.low_stock.map((x: any) => <li key={x.medicine_id}>{x.medicine}: {x.qty} / {x.reorder_level}</li>)}</ul>
        ) : <p className="text-slate-500 text-sm">{t("allBatchesOk")}</p>}
      </Card>
      <Card title={`🔒 ${t("quarantined")}`}>
        {data?.quarantined?.length ? (
          <ul className="text-sm list-disc pl-5">{data.quarantined.map((x: any) => <li key={x.id}>{x.medicine} — {x.batch_no} ({x.qty_remaining})</li>)}</ul>
        ) : <p className="text-slate-500 text-sm">{t("none")}</p>}
      </Card>
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return <div className="bg-white rounded-xl shadow-sm p-4"><div className="text-xs text-slate-500">{label}</div>
    <div className="text-lg font-bold text-teal-800">{value}</div></div>;
}

// ---------- Stock & GRN ----------
function Stock({ user }: { user: User }) {
  const { t } = useT();
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Medicine | null>(null);
  const { data: meds, reload } = useAsync(() => api<Medicine[]>(`/api/v1/medicines?q=${encodeURIComponent(q)}`), [q]);
  const canManage = ["admin", "pharmacist", "storekeeper"].includes(user.role);
  return (
    <>
      <Card title={t("stock")} action={canManage && <AddMedicine onDone={reload} />}>
        <input className={input + " mb-3"} placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-slate-500"><th>SKU</th><th>{t("medicine")}</th><th>{t("drugClass")}</th>
              <th>{t("stockQty")}</th><th>{t("stockValue")}</th><th></th></tr></thead>
            <tbody>{(meds || []).map((m) => (
              <tr key={m.id} className="border-t">
                <td className="py-1">{m.sku}</td>
                <td>{m.generic_name} {m.strength && <span className="text-slate-500">{m.strength}</span>}
                  {m.low_stock && <span className="ml-2 text-xs bg-red-100 text-red-700 px-1 rounded">{t("lowStockTag")}</span>}</td>
                <td>{t(m.drug_class)}</td>
                <td>{Number(m.stock_qty)} {m.base_unit}</td>
                <td>{money(m.stock_value)}</td>
                <td>{canManage && <button className="text-teal-700 underline" onClick={() => setSelected(m)}>{t("receive")}</button>}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </Card>
      {selected && canManage && <GRNForm med={selected} onDone={() => { setSelected(null); reload(); }} />}
    </>
  );
}

function AddMedicine({ onDone }: { onDone: () => void }) {
  const { t } = useT();
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ sku: "", generic_name: "", brand_name: "", dosage_form: "tablet", strength: "", drug_class: "otc", base_unit: "tablet", reorder_level: "0" });
  const [err, setErr] = useState("");
  if (!open) return <button className={btn} onClick={() => setOpen(true)}>+ {t("addMedicine")}</button>;
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    try {
      await api("/api/v1/medicines", { method: "POST", body: { ...f, brand_name: f.brand_name || null, strength: f.strength || null, reorder_level: f.reorder_level } });
      setOpen(false); onDone();
    } catch (x: any) { setErr(x.message); }
  };
  const set = (k: keyof typeof f) => (e: any) => setF({ ...f, [k]: e.target.value });
  return (
    <form onSubmit={save} className="grid grid-cols-2 gap-2 w-full md:w-auto md:min-w-[460px] mt-2">
      <input className={input} placeholder={t("sku")} value={f.sku} onChange={set("sku")} required />
      <input className={input} placeholder={t("generic")} value={f.generic_name} onChange={set("generic_name")} required />
      <input className={input} placeholder={t("brand")} value={f.brand_name} onChange={set("brand_name")} />
      <input className={input} placeholder={t("strength")} value={f.strength} onChange={set("strength")} />
      <input className={input} placeholder={t("form")} value={f.dosage_form} onChange={set("dosage_form")} required />
      <input className={input} placeholder={t("baseUnit")} value={f.base_unit} onChange={set("base_unit")} />
      <select className={input} value={f.drug_class} onChange={set("drug_class")}>
        <option value="otc">{t("otc")}</option><option value="prescription">{t("prescription")}</option><option value="controlled">{t("controlled")}</option>
      </select>
      <input className={input} type="number" placeholder={t("reorderLevel")} value={f.reorder_level} onChange={set("reorder_level")} />
      {err && <p className="col-span-2 text-red-600 text-sm">{err}</p>}
      <button className={btn + " col-span-2"}>{t("save")}</button>
    </form>
  );
}

function GRNForm({ med, onDone }: { med: Medicine; onDone: () => void }) {
  const { t } = useT();
  const [f, setF] = useState({ batch_no: "", expiry_date: "", mfg_date: "", supplier: "", qty: "", cost_price: "", selling_price: "" });
  const [err, setErr] = useState("");
  const set = (k: keyof typeof f) => (e: any) => setF({ ...f, [k]: e.target.value });
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    try {
      await api("/api/v1/grn", { method: "POST", body: {
        medicine_id: med.id, batch_no: f.batch_no, expiry_date: f.expiry_date, mfg_date: f.mfg_date || null,
        supplier: f.supplier || null, qty: f.qty, cost_price: f.cost_price, selling_price: f.selling_price } });
      onDone();
    } catch (x: any) { setErr(x.message); }
  };
  return (
    <Card title={`${t("grn")}: ${med.generic_name}`}>
      <form onSubmit={save} className="grid grid-cols-1 md:grid-cols-4 gap-2">
        <input className={input} placeholder={t("batchNo")} value={f.batch_no} onChange={set("batch_no")} required />
        <input className={input} type="date" title={t("expiry")} value={f.expiry_date} onChange={set("expiry_date")} required />
        <input className={input} type="date" title={t("mfgDate")} value={f.mfg_date} onChange={set("mfg_date")} />
        <input className={input} placeholder={t("supplier")} value={f.supplier} onChange={set("supplier")} />
        <input className={input} type="number" min="0" step="any" placeholder={t("qty")} value={f.qty} onChange={set("qty")} required />
        <input className={input} type="number" min="0" step="any" placeholder={t("costPrice")} value={f.cost_price} onChange={set("cost_price")} required />
        <input className={input} type="number" min="0" step="any" placeholder={t("sellingPrice")} value={f.selling_price} onChange={set("selling_price")} required />
        <button className={btn}>{t("save")}</button>
        {err && <p className="md:col-span-4 text-red-600 text-sm">{err}</p>}
      </form>
    </Card>
  );
}

// ---------- POS / FEFO dispensing ----------
function POS() {
  const { t } = useT();
  const [q, setQ] = useState("");
  const { data: meds } = useAsync(() => api<Medicine[]>(`/api/v1/medicines?q=${encodeURIComponent(q)}`), [q]);
  const [cart, setCart] = useState<{ med: Medicine; qty: string }[]>([]);
  const [customer, setCustomer] = useState("");
  const [prescriber, setPrescriber] = useState("");
  const [paid, setPaid] = useState("");
  const [receipt, setReceipt] = useState<Sale | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [idemKey, setIdemKey] = useState(() => crypto.randomUUID());

  const add = (m: Medicine) => setCart((c) => c.some((x) => x.med.id === m.id) ? c : [...c, { med: m, qty: "1" }]);
  const needsPrescriber = cart.some((c) => c.med.drug_class !== "otc");

  const submit = async () => {
    setErr(""); setBusy(true);
    try {
      const sale = await api<Sale>("/api/v1/sales", {
        method: "POST",
        headers: { "Idempotency-Key": idemKey },
        body: {
          items: cart.map((c) => ({ medicine_id: c.med.id, qty: c.qty })),
          customer_name: customer || null, prescriber_name: prescriber || null,
          payment_method: "cash", amount_paid: paid === "" ? null : paid,
        },
      });
      setReceipt(sale); setCart([]); setCustomer(""); setPrescriber(""); setPaid(""); setIdemKey(crypto.randomUUID());
    } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  if (receipt) return <Receipt sale={receipt} onNew={() => setReceipt(null)} />;

  return (
    <div className="grid md:grid-cols-2 gap-4">
      <Card title={t("pos")}>
        <input className={input + " mb-3"} placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
        <ul className="max-h-96 overflow-y-auto divide-y">
          {(meds || []).filter((m) => Number(m.stock_qty) > 0).map((m) => (
            <li key={m.id} className="py-2 flex justify-between items-center gap-2">
              <div><div className="font-medium text-sm">{m.generic_name} {m.strength}</div>
                <div className="text-xs text-slate-500">{m.brand_name} · {t(m.drug_class)} · {Number(m.stock_qty)} {m.base_unit}</div></div>
              <button className="text-teal-700 text-sm underline" onClick={() => add(m)}>{t("addToCart")}</button>
            </li>))}
        </ul>
      </Card>
      <Card title={t("cart")}>
        {!cart.length ? <p className="text-sm text-slate-500">{t("cartEmpty")}</p> : (
          <ul className="space-y-2 mb-3">{cart.map((c, i) => (
            <li key={c.med.id} className="flex items-center gap-2 text-sm">
              <span className="flex-1">{c.med.generic_name}</span>
              <input type="number" min="1" step="any" className="border rounded w-24 p-1" value={c.qty}
                onChange={(e) => setCart(cart.map((x, j) => j === i ? { ...x, qty: e.target.value } : x))} />
              <button className="text-red-600" onClick={() => setCart(cart.filter((_, j) => j !== i))}>✕</button>
            </li>))}</ul>
        )}
        <input className={input + " mb-2"} placeholder={t("customer")} value={customer} onChange={(e) => setCustomer(e.target.value)} />
        <input className={input + " mb-2"} placeholder={needsPrescriber ? t("prescriber") + " *" : t("prescriber")} value={prescriber} onChange={(e) => setPrescriber(e.target.value)} />
        <input className={input + " mb-3"} type="number" min="0" placeholder={t("paid")} value={paid} onChange={(e) => setPaid(e.target.value)} />
        {err && <p className="text-red-600 text-sm mb-2">{err}</p>}
        <button className={btn + " w-full"} disabled={!cart.length || busy || (needsPrescriber && !prescriber)} onClick={submit}>
          {busy ? "..." : t("submit")}
        </button>
        <p className="text-xs text-slate-500 mt-2">FEFO: {t("expiry")} ↑</p>
      </Card>
    </div>
  );
}

function Receipt({ sale, onNew }: { sale: Sale; onNew: () => void }) {
  const { t } = useT();
  return (
    <Card title={`${t("receipt")} ${sale.receipt_no}`} action={
      <div className="flex gap-2 print:hidden">
        <button className={btn} onClick={() => window.print()}>{t("print")}</button>
        <button className={btn} onClick={onNew}>{t("newSale")}</button>
      </div>}>
      <div id="receipt" className="max-w-md mx-auto text-sm">
        <div className="text-center font-bold">MediTrack</div>
        <div className="text-center text-xs text-slate-500">{dateTz(sale.created_at)}</div>
        {sale.customer_name && <div>{t("customer")}: {sale.customer_name}</div>}
        {sale.prescriber_name && <div>{t("prescriber")}: {sale.prescriber_name}</div>}
        <table className="w-full mt-2"><tbody>{sale.lines.map((l) => (
          <tr key={l.id} className="border-b"><td className="py-1">{l.medicine}<div className="text-xs text-slate-500">{l.batch_no} · {l.expiry_date}</div></td>
            <td className="text-right">{Number(l.qty)} × {money(l.unit_price)}</td><td className="text-right">{money(l.line_total)}</td></tr>))}</tbody></table>
        <div className="flex justify-between font-bold mt-2"><span>{t("total")}</span><span>{money(sale.total_amount)}</span></div>
        <div className="flex justify-between"><span>{t("paid")}</span><span>{money(sale.amount_paid)}</span></div>
        {Number(sale.balance_due) > 0 && <div className="flex justify-between text-red-600"><span>{t("balance")}</span><span>{money(sale.balance_due)}</span></div>}
      </div>
    </Card>
  );
}

// ---------- Sales & returns ----------
function Sales({ user }: { user: User }) {
  const { t } = useT();
  const { data: sales, reload, err, setErr } = useAsync(() => api<Sale[]>("/api/v1/sales"), []);
  const [open, setOpen] = useState<Sale | null>(null);
  const [ret, setRet] = useState<{ line: SaleLine; qty: string; dest: "SALEABLE" | "QUARANTINE" } | null>(null);
  const canReturn = ["admin", "pharmacist", "dispenser"].includes(user.role);

  const doReturn = async () => {
    if (!ret || !open) return;
    try {
      const s = await api<Sale>(`/api/v1/sales/${open.id}/return`, { method: "POST",
        body: { line_id: ret.line.id, qty: ret.qty, destination: ret.dest, reason: "" } });
      setOpen(s); setRet(null); reload();
    } catch (e: any) { setErr(e.message); }
  };
  const doVoid = async (s: Sale) => {
    const reason = prompt(t("reason") + "?");
    if (!reason || reason.length < 3) return;
    try { await api(`/api/v1/sales/${s.id}/void?reason=${encodeURIComponent(reason)}`, { method: "POST" }); setOpen(null); reload(); }
    catch (e: any) { setErr(e.message); }
  };

  return (
    <Card title={`${t("todaySales")}`} action={<button className={btn} onClick={reload}>↻</button>}>
      {err && <p className="text-red-600 text-sm mb-2">{err}</p>}
      {!sales?.length ? <p className="text-sm text-slate-500">{t("noData")}</p> : (
        <table className="w-full text-sm">
          <thead><tr className="text-left text-slate-500"><th>{t("receiptNo")}</th><th>{t("customer")}</th><th>{t("total")}</th><th>{t("status")}</th><th></th></tr></thead>
          <tbody>{sales.map((s) => (
            <tr key={s.id} className="border-t">
              <td className="py-1">{s.receipt_no}</td><td>{s.customer_name || "-"}</td>
              <td>{money(s.total_amount)}</td><td>{s.payment_status}</td>
              <td><button className="text-teal-700 underline" onClick={() => setOpen(s)}>{t("receipt")}</button></td>
            </tr>))}</tbody>
        </table>
      )}
      {open && (
        <div className="mt-4 border-t pt-4">
          <h3 className="font-semibold mb-2">{open.receipt_no} · {dateTz(open.created_at)}</h3>
          <table className="w-full text-sm mb-3"><tbody>{open.lines.map((l) => (
            <tr key={l.id} className="border-b"><td className="py-1">{l.medicine} <span className="text-xs text-slate-500">({l.batch_no})</span></td>
              <td>{Number(l.qty)} / {t("returnQty")}: {Number(l.returned_qty)}</td><td className="text-right">{money(l.line_total)}</td>
              <td className="text-right">{canReturn && open.payment_status !== "voided" && Number(l.qty) > Number(l.returned_qty) &&
                <button className="text-teal-700 underline" onClick={() => setRet({ line: l, qty: "1", dest: "SALEABLE" })}>{t("returnItem")}</button>}</td>
            </tr>))}</tbody></table>
          {ret && (
            <div className="bg-slate-50 rounded-lg p-3 flex flex-wrap gap-2 items-center text-sm">
              <input type="number" className="border rounded p-1 w-24" value={ret.qty} onChange={(e) => setRet({ ...ret, qty: e.target.value })} />
              <select className="border rounded p-1" value={ret.dest} onChange={(e) => setRet({ ...ret, dest: e.target.value as any })}>
                <option value="SALEABLE">{t("saleable")}</option><option value="QUARANTINE">{t("quarantine")}</option>
              </select>
              <button className={btn} onClick={doReturn}>{t("submit")}</button>
              <button onClick={() => setRet(null)}>{t("close")}</button>
            </div>
          )}
          {user.role === "admin" && open.payment_status !== "voided" &&
            <button className="mt-3 text-red-600 underline text-sm" onClick={() => doVoid(open)}>{t("voidSale")}</button>}
        </div>
      )}
    </Card>
  );
}

// ---------- Recalls & traceability ----------
function Recalls({ user }: { user: User }) {
  const { t } = useT();
  const [medId, setMedId] = useState<number | "">("");
  const { data: meds } = useAsync(() => api<Medicine[]>("/api/v1/medicines"), []);
  const { data: batches, reload: reloadBatches } = useAsync(
    () => (medId ? api<any[]>(`/api/v1/medicines/${medId}/batches`) : Promise.resolve([])), [medId]);
  const { data: recalls, reload: reloadRecalls, err, setErr } = useAsync(() => api<any[]>("/api/v1/recalls"), []);
  const [trace, setTrace] = useState<any>(null);
  const [reason, setReason] = useState("");
  const canRecall = ["admin", "pharmacist"].includes(user.role);

  const showTrace = async (b: any) => setTrace(await api(`/api/v1/batches/${b.id}/trace`));
  const recall = async (b: any) => {
    if (reason.trim().length < 3) { setErr(t("reason") + "?"); return; }
    try { const r = await api<any>("/api/v1/recalls", { method: "POST", body: { batch_id: b.id, reason } }); setTrace(r.trace); setReason(""); reloadBatches(); reloadRecalls(); }
    catch (e: any) { setErr(e.message); }
  };
  const close = async (id: number) => { await api(`/api/v1/recalls/${id}/close`, { method: "PATCH" }); reloadRecalls(); };

  return (
    <>
      <Card title={t("trace")}>
        <select className={input + " mb-3"} value={medId} onChange={(e) => { setMedId(e.target.value ? Number(e.target.value) : ""); setTrace(null); }}>
          <option value="">—</option>
          {(meds || []).map((m) => <option key={m.id} value={m.id}>{m.generic_name} {m.strength || ""}</option>)}
        </select>
        {batches && batches.length > 0 && (
          <table className="w-full text-sm"><thead><tr className="text-left text-slate-500"><th>{t("batch")}</th><th>{t("expiry")}</th><th>{t("qty")}</th><th>{t("status")}</th><th></th></tr></thead>
            <tbody>{batches.map((b) => (
              <tr key={b.id} className="border-t">
                <td className="py-1">{b.batch_no}</td><td>{b.expiry_date}</td><td>{Number(b.qty_remaining)}</td><td>{t(b.status.toLowerCase() === "quarantined" ? "quarantinedTag" : b.status.toLowerCase())}</td>
                <td className="text-right space-x-2">
                  <button className="text-teal-700 underline" onClick={() => showTrace(b)}>{t("trace")}</button>
                  {canRecall && b.status !== "RECALLED" && <button className="text-red-600 underline" onClick={() => recall(b)}>{t("recallBatch")}</button>}
                </td>
              </tr>))}</tbody></table>
        )}
        {canRecall && <input className={input + " mt-3"} placeholder={t("reason")} value={reason} onChange={(e) => setReason(e.target.value)} />}
        {err && <p className="text-red-600 text-sm mt-2">{err}</p>}
      </Card>
      {trace && (
        <Card title={`${t("receiptsList")}: ${trace.batch.batch_no}`}>
          {trace.receipts.length ? (
            <table className="w-full text-sm"><thead><tr className="text-left text-slate-500"><th>{t("receiptNo")}</th><th>{t("customer")}</th><th>{t("prescriber")}</th><th>{t("qty")}</th><th>{t("date")}</th></tr></thead>
              <tbody>{trace.receipts.map((r: any) => (
                <tr key={r.receipt_no} className="border-t"><td className="py-1">{r.receipt_no}</td><td>{r.customer}</td><td>{r.prescriber}</td><td>{Number(r.qty)}</td><td>{dateTz(r.date)}</td></tr>))}</tbody></table>
          ) : <p className="text-sm text-slate-500">{t("noData")}</p>}
        </Card>
      )}
      <Card title={t("recalls")}>
        {!recalls?.length ? <p className="text-sm text-slate-500">{t("none")}</p> : (
          <ul className="divide-y text-sm">{recalls.map((r) => (
            <li key={r.id} className="py-2 flex justify-between gap-2">
              <span>{r.medicine} — {r.batch_no}: {r.reason} <span className={r.status === "OPEN" ? "text-red-600" : "text-slate-500"}>[{r.status}]</span></span>
              {user.role === "admin" && r.status === "OPEN" && <button className="text-teal-700 underline" onClick={() => close(r.id)}>{t("close")}</button>}
            </li>))}</ul>
        )}
      </Card>
    </>
  );
}

// ---------- Expenses & cold chain ----------
function Ops({ user }: { user: User }) {
  const { t } = useT();
  const { data: temps, reload: reloadTemps } = useAsync(() => api<any[]>("/api/v1/temperature-logs"), []);
  const { data: expenses, reload: reloadExp, err, setErr } = useAsync(
    () => user.role === "admin" ? api<any[]>("/api/v1/expenses") : Promise.resolve([]), []);
  const [ex, setEx] = useState({ title: "", category: "", amount: "", expense_date: new Date().toISOString().slice(0, 10) });
  const [tp, setTp] = useState({ storage_unit: "", temp_c: "" });

  const addExpense = async (e: FormEvent) => {
    e.preventDefault();
    try { await api("/api/v1/expenses", { method: "POST", body: { ...ex, amount: ex.amount }, }); setEx({ ...ex, title: "", amount: "" }); reloadExp(); }
    catch (x: any) { setErr(x.message); }
  };
  const addTemp = async (e: FormEvent) => {
    e.preventDefault();
    try { await api("/api/v1/temperature-logs", { method: "POST", body: { ...tp, temp_c: tp.temp_c } }); setTp({ ...tp, temp_c: "" }); reloadTemps(); }
    catch (x: any) { setErr(x.message); }
  };

  return (
    <>
      {err && <p className="text-red-600 text-sm mb-2">{err}</p>}
      <div className="grid md:grid-cols-2 gap-4">
        <Card title={`🧊 ${t("temperature")}`}>
          <form onSubmit={addTemp} className="flex gap-2 mb-3">
            <input className={input} placeholder={t("storageUnit")} value={tp.storage_unit} onChange={(e) => setTp({ ...tp, storage_unit: e.target.value })} required />
            <input className={input + " w-28"} type="number" step="0.1" placeholder={t("tempC")} value={tp.temp_c} onChange={(e) => setTp({ ...tp, temp_c: e.target.value })} required />
            <button className={btn}>{t("save")}</button>
          </form>
          <ul className="text-sm divide-y max-h-72 overflow-y-auto">{(temps || []).map((x) => (
            <li key={x.id} className="py-1 flex justify-between">
              <span>{x.storage_unit} · {x.temp_c}°C · {dateTz(x.recorded_at)}</span>
              {x.is_excursion && <span className="text-red-600 font-semibold">{t("excursion")}</span>}
            </li>))}</ul>
        </Card>
        {user.role === "admin" && (
          <Card title={`💸 ${t("expense")}`}>
            <form onSubmit={addExpense} className="grid grid-cols-2 gap-2 mb-3">
              <input className={input} placeholder={t("title")} value={ex.title} onChange={(e) => setEx({ ...ex, title: e.target.value })} required />
              <input className={input} placeholder={t("category")} value={ex.category} onChange={(e) => setEx({ ...ex, category: e.target.value })} required />
              <input className={input} type="number" placeholder={t("amount")} value={ex.amount} onChange={(e) => setEx({ ...ex, amount: e.target.value })} required />
              <input className={input} type="date" value={ex.expense_date} onChange={(e) => setEx({ ...ex, expense_date: e.target.value })} />
              <button className={btn + " col-span-2"}>{t("addExpense")}</button>
            </form>
            <ul className="text-sm divide-y max-h-72 overflow-y-auto">{(expenses || []).map((x) => (
              <li key={x.id} className="py-1 flex justify-between"><span>{x.expense_date} · {x.title} ({x.category})</span><span>{money(x.amount)}</span></li>))}</ul>
          </Card>
        )}
      </div>
    </>
  );
}

// ---------- Reports ----------
function Reports() {
  const { t } = useT();
  const [period, setPeriod] = useState<"daily" | "monthly" | "yearly">("daily");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const { data: r, err } = useAsync(() => api<any>(`/api/v1/reports/summary?period=${period}&date=${date}`), [period, date]);

  const exportCsv = () => {
    if (!r) return;
    const rows: (string | number)[][] = [
      ["period", r.period], ["start", r.start], ["end", r.end], ["sales_count", r.sales_count],
      ["revenue", r.revenue], ["cogs", r.cogs], ["gross_profit", r.gross_profit], ["expenses", r.expenses],
      ["expired_loss", r.expired_loss], ["net_profit", r.net_profit], ["stock_value", r.stock_value],
      ...r.breakdown.map((b: any) => ["breakdown:" + b.label, b.revenue]),
    ];
    const csv = rows.map((x) => x.join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a"); a.href = url; a.download = `meditrack-${period}-${date}.csv`; a.click();
  };

  return (
    <Card title={t("reports")} action={<button className={btn} onClick={exportCsv} disabled={!r}>{t("exportCsv")}</button>}>
      <div className="flex flex-wrap gap-2 mb-4">
        {(["daily", "monthly", "yearly"] as const).map((p) => (
          <button key={p} onClick={() => setPeriod(p)} className={`px-3 py-1 rounded-full text-sm border ${period === p ? "bg-teal-600 text-white border-teal-600" : "bg-white"}`}>{t(p)}</button>
        ))}
        <input type="date" className="border rounded px-2 py-1 text-sm" value={date} onChange={(e) => setDate(e.target.value)} />
      </div>
      {err && <p className="text-red-600 text-sm">{err}</p>}
      {r && (
        <>
          <p className="text-xs text-slate-500 mb-3">{r.start} → {r.end}</p>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
            <Stat label={t("revenue")} value={money(r.revenue)} />
            <Stat label={t("cogs")} value={money(r.cogs)} />
            <Stat label={t("grossProfit")} value={money(r.gross_profit)} />
            <Stat label={t("expenses")} value={money(r.expenses)} />
            <Stat label={t("expiredLoss")} value={money(r.expired_loss)} />
            <Stat label={t("netProfit")} value={money(r.net_profit)} />
            <Stat label={t("stockValuation")} value={money(r.stock_value)} />
            <Stat label={t("salesCount")} value={String(r.sales_count)} />
          </div>
          <h3 className="font-semibold text-sm mb-1">{t("byMethod")}</h3>
          <ul className="text-sm mb-4">{Object.entries(r.collected_by_method).map(([k, v]) => <li key={k}>{k}: {money(v as string)}</li>)}</ul>
          {r.breakdown.length > 0 && (
            <table className="w-full text-sm"><tbody>{r.breakdown.map((b: any) => (
              <tr key={b.label} className="border-t"><td className="py-1">{b.label}</td><td className="text-right">{money(b.revenue)}</td></tr>))}</tbody></table>
          )}
        </>
      )}
    </Card>
  );
}
