import { useMemo, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { HBar } from "../components/Charts";
import { ErrorState, Loading, SectionLabel } from "../components/States";
import { useCurrency, useMoney } from "../lib/currency";
import { api, type EstimateInput, type EstimateResult, type Meta } from "../lib/api";
import { featureLabel, n, pct, priceBand, convertPriceInput } from "../lib/format";
import { useApi } from "../lib/useApi";

type Form = { building: string; district: string; area: string; rooms: string; floor: string; total: string; price: string };
const EMPTY: Form = { building: "", district: "", area: "", rooms: "", floor: "", total: "", price: "" };

function validate(f: Form, band: ReturnType<typeof priceBand>): Partial<Record<keyof Form, string>> {
  const e: Partial<Record<keyof Form, string>> = {};
  const num = (v: string) => (v.trim() === "" ? null : Number(v));
  if (!f.district) e.district = "Choose a district.";
  const area = num(f.area);
  if (area == null) e.area = "Enter the total area.";
  else if (!Number.isFinite(area) || area <= 0) e.area = "Area must be a positive number.";
  else if (area > 2000) e.area = "Area looks too large; check the value.";
  const rooms = num(f.rooms);
  if (rooms != null && (!Number.isInteger(rooms) || rooms < 1 || rooms > 20)) e.rooms = "Rooms must be a whole number from 1 to 20.";
  const floor = num(f.floor);
  const total = num(f.total);
  if (floor != null && (!Number.isInteger(floor) || floor < 1 || floor > 60)) e.floor = "Floor must be a whole number from 1 to 60.";
  if (total != null && (!Number.isInteger(total) || total < 1 || total > 60)) e.total = "Total floors must be a whole number from 1 to 60.";
  if (floor != null && total != null && !e.floor && !e.total && floor > total) e.floor = "Floor cannot exceed the building's total floors.";
  const price = num(f.price);
  if (price != null && (!Number.isFinite(price) || price <= 0)) e.price = "Price must be a positive number.";
  else if (price != null && band && price < band.min)
    e.price = `A monthly rent below ${band.minLabel} is not plausible; check the amount and the currency.`;
  else if (price != null && band && price > band.max)
    e.price = `A monthly rent above ${band.maxLabel} is not plausible; check the amount and the currency.`;
  return e;
}

export default function Estimator() {
  const meta = useApi(() => api.meta(), []);
  // The header switch decides the currency for both the figures shown and the
  // price typed in, so the two can never disagree.
  const { currency, setCurrency, rate } = useCurrency();
  const [form, setForm] = useState<Form>(EMPTY);
  const [priceCurrency, setPriceCurrency] =
    useState<"AMD" | "USD">("AMD");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<EstimateResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const band = priceBand(meta.data?.limits, currency, rate?.amd_per_usd ?? null);
  const originalBand = priceBand(
    meta.data?.limits, priceCurrency,
    rate?.amd_per_usd ?? null
  );

  const errors = validate(form, originalBand && band
    ? { ...originalBand, minLabel: band.minLabel, maxLabel: band.maxLabel }
    : originalBand);

  const displayPrice = convertPriceInput(
    form.price, priceCurrency, currency,
    rate?.amd_per_usd ?? null
  );
  const set = (k: keyof Form) => (v: string) => {
    if (k === "price") setPriceCurrency(currency);
    setForm((f) => ({ ...f, [k]: v }));
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (busy || Object.keys(errors).length) return;
    setBusy(true);
    setError(null);
    const body: EstimateInput = {
      district: form.district,
      area_sqm: Number(form.area),
      rooms: form.rooms ? Number(form.rooms) : null,
      floor: form.floor ? Number(form.floor) : null,
      total_floors: form.total ? Number(form.total) : null,
      building_type: form.building || null,
      renovation_condition: null,
      advertised_price: form.price ? Number(form.price) : null,
      currency: form.price ? priceCurrency : currency,
    };
    try {
      const r = await api.estimate(body);
      setResult(r);
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const show = (k: keyof Form) => (touched ? errors[k] : undefined);

  return (
    <div className="mx-auto max-w-[1320px] px-5 py-12 md:px-8 md:py-16">
      <div className="grid gap-12 lg:grid-cols-[420px_1fr]">
        <div>
          <SectionLabel>Fair Price Estimator</SectionLabel>
          <h1 className="mt-5 font-display text-4xl leading-tight md:text-5xl">What should this apartment rent for?</h1>
          <p className="mt-4 text-slate">
            Describe the apartment. The estimate comes from a model trained on real Yerevan rental listings and is
            shown with a range and the most similar listings.
          </p>

          {meta.loading && <Loading label="Loading districts…" />}
          {meta.error && <ErrorState message={meta.error} onRetry={meta.reload} />}
          {meta.data && (
            <form onSubmit={submit} noValidate className="mt-8 space-y-8">
              <Fieldset title="Location">
                <Field label="District" required error={show("district")}>
                  <select className="field" value={form.district} onChange={(e) => set("district")(e.target.value)} aria-invalid={!!show("district")}>
                    <option value="">Select a district</option>
                    {meta.data.districts.map((d) => (
                      <option key={d.name} value={d.name}>
                        {d.name} ({n(d.listings)} listings)
                      </option>
                    ))}
                  </select>
                </Field>
              </Fieldset>

              <Fieldset title="Apartment">
                <div className="grid grid-cols-2 gap-4">
                  <Field label="Total area, m²" required error={show("area")}>
                    <input className="field num" inputMode="decimal" value={form.area} onChange={(e) => set("area")(e.target.value)} aria-invalid={!!show("area")} placeholder="e.g. 70" />
                  </Field>
                  <Field label="Rooms" error={show("rooms")}>
                    <input className="field num" inputMode="numeric" value={form.rooms} onChange={(e) => set("rooms")(e.target.value)} aria-invalid={!!show("rooms")} placeholder="e.g. 2" />
                  </Field>
                  <Field label="Floor" error={show("floor")}>
                    <input className="field num" inputMode="numeric" value={form.floor} onChange={(e) => set("floor")(e.target.value)} aria-invalid={!!show("floor")} placeholder="e.g. 5" />
                  </Field>
                  <Field label="Floors in building" error={show("total")}>
                    <input className="field num" inputMode="numeric" value={form.total} onChange={(e) => set("total")(e.target.value)} aria-invalid={!!show("total")} placeholder="e.g. 9" />
                  </Field>
                </div>
                <Field label="Building type">
                  <select aria-label="Building type" className="field" value={form.building} onChange={e => set("building")(e.target.value)}>
                    <option value="">Not specified</option>
                    {meta.data.building_types.map(o => <option key={o.value} value={o.value}>{o.value} ({n(o.training_rows)} listings)</option>)}
                  </select>
                </Field>
              </Fieldset>

              <Fieldset title="Advertised price (optional)">
                <div className="grid grid-cols-[1fr_7rem] gap-4">
                  <Field label={`Monthly rent, ${currency}`} error={show("price")}>
                    <input className="field num" inputMode="decimal" value={displayPrice} onChange={(e) => set("price")(e.target.value)} aria-invalid={!!show("price")} placeholder={currency === "USD" ? "e.g. 1100" : "e.g. 400000"} />
                  </Field>
                  <Field label="Currency">
                    <select className="field" value={currency} onChange={(e) => setCurrency(e.target.value as "AMD" | "USD")} aria-label="Currency for prices">
                      <option value="AMD">AMD</option>
                      <option value="USD" disabled={!rate}>USD</option>
                    </select>
                  </Field>
                </div>
                {rate && (
                  <p className="text-xs text-muted">
                    Prices are converted at {rate.amd_per_usd.toLocaleString("en-US", { maximumFractionDigits: 2 })} AMD per USD
                    ({rate.source}, {rate.effective_date ?? "date unknown"}, {rate.status}, {rate.is_fresh ? "fresh" : "stale"}). The whole app uses this rate.
                  </p>
                )}
                {band && (
                  <p className="text-xs text-muted">
                    Accepted range: {band.minLabel} to {band.maxLabel} per month.
                  </p>
                )}
              </Fieldset>

              {error && <ErrorState message={error} />}
              <div className="flex items-center gap-4">
                <button type="submit" className="btn-primary" disabled={busy}>
                  {busy ? "Estimating…" : "Estimate fair rent"}
                </button>
                <button
                  type="button"
                  className="text-sm font-semibold text-slate underline underline-offset-4"
                  onClick={() => {
                    setForm(EMPTY);
                    setTouched(false);
                    setResult(null);
                    setError(null);
                  }}
                >
                  Reset
                </button>
              </div>
            </form>
          )}
        </div>

        <div ref={resultRef} className="min-w-0 scroll-mt-24">
          {busy && <Loading label="Running the model…" />}
          {!result && !busy && <Placeholder meta={meta.data} />}
          {result && !busy && <Result r={result} meta={meta.data} />}
        </div>
      </div>
    </div>
  );
}

function Fieldset({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="space-y-4 border-t border-line pt-5">
      <legend className="pr-3 text-xs font-bold uppercase tracking-[0.18em] text-slate">{title}</legend>
      {children}
    </fieldset>
  );
}

function Field({ label, required, error, children }: { label: string; required?: boolean; error?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-semibold">
        {label}
        {required && <span className="text-crimson"> *</span>}
      </span>
      {children}
      {error && <span className="mt-1 block text-xs text-crimson">{error}</span>}
    </label>
  );
}

function Placeholder({ meta }: { meta: Meta | null }) {
  const { money } = useMoney();
  const m = meta?.model;
  return (
    <div className="flex h-full min-h-[420px] flex-col justify-between bg-deep p-8 text-paper md:p-10">
      <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-coral">Your estimate will appear here</p>
      <div>
        <p className="font-display text-3xl leading-snug md:text-4xl">
          A number, a range, and the listings behind them.
        </p>
        {m && (
          <dl className="mt-8 grid grid-cols-2 gap-6 border-t border-white/15 pt-6 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-paper/60">Trained on</dt>
              <dd className="num mt-1 text-lg font-bold">{n(m.data.rows_used)} listings</dd>
            </div>
            <div>
              <dt className="text-paper/60">Typical error (MAE)</dt>
              <dd className="num mt-1 text-lg font-bold">{money(m.validation.test.mae_amd)}</dd>
            </div>
            <div>
              <dt className="text-paper/60">Model</dt>
              <dd className="mt-1 text-lg font-bold">{m.algorithm}</dd>
            </div>
          </dl>
        )}
      </div>
    </div>
  );
}

function Result({ r, meta }: { r: EstimateResult; meta: Meta | null }) {
  const { money, otherMoney, perSqm, currency, amdPerUsd } = useMoney();
  const model = meta?.model;
  const importance = useMemo(
    () => (model?.feature_importance ?? []).filter((f) => f.importance > 0).map((f) => ({ label: featureLabel[f.feature] ?? f.feature, value: f.importance })),
    [model],
  );

  if (r.refusal || !r.estimate) {
    return (
      <div className="space-y-6">
        <div className="border-l-4 border-coral bg-white p-6">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate">No reliable estimate</p>
          <p className="mt-2 text-lg">{r.refusal}</p>
        </div>
        <Comparables r={r} />
      </div>
    );
  }
  const e = r.estimate;
  const c = r.comparison;
  const verdict = c && {
    below: { text: "Below the estimated market range", tone: "text-slate" },
    within: { text: "Within the estimated market range", tone: "text-navy" },
    above: { text: "Above the estimated market range", tone: "text-crimson" },
  }[c.assessment];
  const lo = Math.min(e.low_amd, c?.advertised_amd ?? Infinity) * 0.9;
  const hi = Math.max(e.high_amd, c?.advertised_amd ?? 0) * 1.1;
  const x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  const districtPsm = r.district_stats.median_rent_per_sqm_amd;

  return (
    <div className="space-y-10">
      <section className="bg-navy p-7 text-paper md:p-10">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-coral">Estimated fair monthly rent</p>
          <p className="text-xs text-paper/50">
            {r.input.district}{r.input.building_type && " · " + r.input.building_type} · {r.input.area_sqm} m²{r.input.rooms ? ` · ${r.input.rooms} rooms` : ""}
          </p>
        </div>
        <p className="num mt-4 font-display text-5xl md:text-7xl">{money(e.estimate_amd)}</p>
        {amdPerUsd && (
          <p className="num mt-1 text-paper/60">{otherMoney(e.estimate_amd)} per month at {amdPerUsd?.toLocaleString("en-US", { maximumFractionDigits: 2 })} AMD per USD</p>
        )}

        <div className="mt-10">
          <div className="relative h-14">
            <div className="absolute top-6 h-2 w-full bg-white/10" />
            <div className="absolute top-6 h-2 bg-coral" style={{ left: x(e.low_amd), width: `calc(${x(e.high_amd)} - ${x(e.low_amd)})` }} />
            <div className="absolute top-3 h-8 w-0.5 bg-paper" style={{ left: x(e.estimate_amd) }} />
            {c && (
              <div className="absolute top-0 -translate-x-1/2 text-center" style={{ left: x(c.advertised_amd) }}>
                <div className="mx-auto h-3.5 w-3.5 rotate-45 border-2 border-paper bg-crimson" />
              </div>
            )}
          </div>
          <div className="num flex justify-between text-xs text-paper/70">
            <span>Low {money(e.low_amd)}</span>
            <span>High {money(e.high_amd)}</span>
          </div>
          <p className="mt-3 text-xs text-paper/50">
            Coral band: {Math.round(e.interval_level * 100)}% range. On held-out test listings, {model ? `${(model.interval.test_coverage * 100).toFixed(1)}%` : "a share"} of actual rents fell inside it.
            {c && " Red marker: advertised price."}
          </p>
        </div>
      </section>

      {r.warnings.length > 0 && (
        <ul className="border-l-4 border-coral bg-white px-5 py-4 text-sm">
          {r.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}

      {c && verdict && (
        <section>
          <SectionLabel>Advertised price</SectionLabel>
          <p className={`mt-4 font-display text-3xl ${verdict.tone}`}>{verdict.text}</p>
          <div className="mt-6 grid gap-px bg-line sm:grid-cols-3">
            <Cell label="Advertised rent" value={money(c.advertised_amd)} sub={r.input.currency !== currency ? `entered as ${n(r.input.advertised_price)} ${r.input.currency}` : undefined} />
            <Cell label="Difference from estimate" value={`${c.difference_amd > 0 ? "+" : ""}${money(c.difference_amd)}`} />
            <Cell label="Percentage difference" value={pct(c.difference_pct, 1)} />
          </div>
          <p className="mt-3 text-sm text-slate">
            Difference = advertised price − estimated rent; percentage = difference ÷ estimate × 100. A price outside
            the range is not proof of overpricing: condition, furniture and renovation are not in the data.
          </p>
        </section>
      )}

      <section>
        <SectionLabel>Rent per square metre</SectionLabel>
        <div className="mt-6 grid gap-px bg-line sm:grid-cols-3">
          <Cell label="This apartment (estimate)" value={perSqm(e.rent_per_sqm_amd)} />
          {c && <Cell label="This apartment (advertised)" value={perSqm(c.advertised_per_sqm_amd)} />}
          <Cell label={`${r.input.district} median (all listings)`} value={perSqm(districtPsm)} sub={`${n(r.district_stats.listings)} listings`} />
        </div>
        <p className="mt-3 text-xs text-muted">The first figures describe this apartment; the district median is a district-wide statistic.</p>
      </section>

      <Comparables r={r} />

      <section className="grid gap-10 md:grid-cols-2">
        <div>
          <SectionLabel>What the model relies on</SectionLabel>
          <p className="mt-3 text-sm text-slate">
            Permutation importance on held-out listings: how much the error grows when a field is scrambled. It shows
            association in the data, not cause.
          </p>
          <div className="mt-5">
            <HBar rows={importance} format={(v) => v.toFixed(3)} />
          </div>
        </div>
        <div>
          <SectionLabel>About this prediction</SectionLabel>
          <dl className="mt-4 space-y-2.5 text-sm">
            <Row k="Model version" v={r.model_version} />
            <Row k="Predicted at" v={new Date(r.predicted_at).toLocaleString("en-US")} />
            {model && <Row k="Algorithm" v={model.algorithm} />}
            {model && <Row k="Training listings" v={n(model.data.rows_used)} />}
            {model && <Row k={`Listings in ${r.input.district}`} v={n(model.district_counts[r.input.district])} />}
            {model && <Row k="Test MAE / R²" v={`${money(model.validation.test.mae_amd)} / ${model.validation.test.r2.toFixed(2)}`} />}
          </dl>
          <p className="mt-4 text-xs text-muted">
            Estimates are informational and depend on the data collected in December 2026. <Link to="/about" className="underline">Methodology and limitations</Link>
          </p>
        </div>
      </section>
    </div>
  );
}

function Comparables({ r }: { r: EstimateResult }) {
  const { money, perSqm } = useMoney();
  return (
    <section>
      <SectionLabel>Similar apartments in your area</SectionLabel>
      <p className="mt-3 text-sm text-slate">
        {r.comparables_considered > 0
          ? `${n(r.comparables_considered)} listings in ${r.input.district} within ±25% of the area${r.input.rooms ? ` and with ${r.input.rooms} rooms` : ""} were considered; the closest ${r.comparables.length} distinct apartments are shown.`
          : "No listings in this district match the size and room count closely enough."}
      </p>
      {r.comparables.length > 0 && (
        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-sm">
            <thead className="border-b-2 border-navy text-xs uppercase tracking-wider text-slate">
              <tr>
                <th className="py-2 pr-3 font-semibold">Area</th>
                <th className="py-2 pr-3 font-semibold">Rooms</th>
                <th className="py-2 pr-3 font-semibold">Floor</th>
                <th className="py-2 pr-3 text-right font-semibold">Monthly rent</th>
                <th className="py-2 pr-3 text-right font-semibold">Per m²</th>
                <th className="py-2 font-semibold">Source</th>
              </tr>
            </thead>
            <tbody>
              {r.comparables.map((c, i) => (
                <tr key={i} className="num border-b border-line">
                  <td className="py-2.5 pr-3">{c.area_sqm} m²</td>
                  <td className="py-2.5 pr-3">{c.rooms ?? "—"}</td>
                  <td className="py-2.5 pr-3">{c.floor ? `${c.floor}${c.total_floors ? ` / ${c.total_floors}` : ""}` : "—"}{c.building_type && <small className="block">{c.building_type}</small>}</td>
                  <td className="py-2.5 pr-3 text-right font-semibold">
                    {money(c.rent_amd)}
                    {c.currency_original && c.currency_original !== "AMD" && (
                      <span className="block text-xs font-normal text-muted">listed as {n(c.rent_original)} {c.currency_original}</span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-right">{perSqm(c.rent_per_sqm_amd)}</td>
                  <td className="py-2.5">
                    {c.listing_url ? <a href={c.listing_url} target="_blank" rel="noreferrer" className="underline">{c.source}</a> : c.source}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Cell({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="bg-paper p-5">
      <p className="text-xs text-muted">{label}</p>
      <p className="num mt-2 text-xl font-bold">{value}</p>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-4 border-b border-line pb-2">
      <dt className="text-slate">{k}</dt>
      <dd className="num text-right font-semibold">{v}</dd>
    </div>
  );
}
