import { useMemo, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { HBar } from "../components/Charts";
import { ErrorState, Loading, SectionLabel } from "../components/States";
import { api, type EstimateInput, type EstimateResult, type ExchangeRate, type Meta } from "../lib/api";
import { NOT_SPECIFIED, amd, featureLabel, limitIn, n, pct, perSqm, rateFreshness, toAmd, toDisplay, usd } from "../lib/format";
import { useApi } from "../lib/useApi";

type Form = {
  district: string;
  area: string;
  rooms: string;
  floor: string;
  total: string;
  buildingType: string;
  price: string;
  currency: "AMD" | "USD";
};
const EMPTY: Form = { district: "", area: "", rooms: "", floor: "", total: "", buildingType: "", price: "", currency: "AMD" };

function validate(f: Form, limits?: { rent_min_amd: number; rent_max_amd: number }, rate?: number | null): Partial<Record<keyof Form, string>> {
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
  if (price != null && (!Number.isFinite(price) || price <= 0)) {
    e.price = "Price must be a positive number.";
  } else if (price != null && limits) {
    // The bounds are fixed in AMD; the figure on screen is checked against the
    // AMD equivalent, so the same rent passes in either currency.
    const inAmd = toAmd(price, f.currency, rate ?? null);
    if (inAmd < limits.rent_min_amd)
      e.price = `Monthly rent below ${limitIn(limits.rent_min_amd, f.currency, rate ?? null)} is not a plausible Yerevan rent. Check the amount and the currency.`;
    else if (inAmd > limits.rent_max_amd)
      e.price = `Monthly rent above ${limitIn(limits.rent_max_amd, f.currency, rate ?? null)} is not a plausible Yerevan rent. Check the amount and the currency.`;
  }
  return e;
}

export default function Estimator() {
  const meta = useApi(() => api.meta(), []);
  const [form, setForm] = useState<Form>(EMPTY);
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<EstimateResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const rate = meta.data?.exchange_rate ?? null;
  const amdPerUsd = rate?.amd_per_usd ?? null;
  const errors = validate(form, meta.data?.limits, amdPerUsd);
  const set = (k: keyof Form) => (v: string) => setForm((f) => ({ ...f, [k]: v }));

  /** Switching currency converts the amount the user typed; it never silently
   *  reinterprets $500 as 500 AMD. The conversion runs once off the entered
   *  value, so switching back and forth does not compound rounding. */
  const switchCurrency = (next: "AMD" | "USD") =>
    setForm((f) => {
      if (next === f.currency) return f;
      const entered = f.price.trim() === "" ? null : Number(f.price);
      if (entered == null || !Number.isFinite(entered) || !amdPerUsd) return { ...f, currency: next };
      const inAmd = toAmd(entered, f.currency, amdPerUsd);
      const shown = toDisplay(inAmd, next, amdPerUsd);
      return { ...f, currency: next, price: next === "USD" ? shown.toFixed(2).replace(/\.?0+$/, "") : String(Math.round(shown)) };
    });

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
      building_type: form.buildingType || null,
      renovation_condition: null,
      advertised_price: form.price ? Number(form.price) : null,
      currency: form.currency,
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
              </Fieldset>

              <Fieldset title="Building">
                <Field label="Building type">
                  <select
                    className="field"
                    value={form.buildingType}
                    onChange={(e) => set("buildingType")(e.target.value)}
                    disabled={!meta.data.model_uses_building_features}
                  >
                    <option value="">{NOT_SPECIFIED}</option>
                    {meta.data.building_types.map((b) => (
                      <option key={b.value} value={b.value}>
                        {b.value}
                        {b.training_rows != null ? ` (${n(b.training_rows)} listings)` : ""}
                      </option>
                    ))}
                  </select>
                </Field>
                {form.buildingType && !meta.data.building_types.find((b) => b.value === form.buildingType)?.well_evidenced && (
                  <p className="text-xs text-coral">
                    Few listings of this type are in the training data, so it moves the estimate very little.
                  </p>
                )}
                <p className="text-xs text-muted">
                  Leave this as {NOT_SPECIFIED} when the listing does not say. The options are the categories the
                  trained model has actually seen; the model learns what each is worth from the listings themselves.
                </p>
              </Fieldset>

              <Fieldset title="Advertised price (optional)">
                <div className="grid grid-cols-[1fr_7rem] gap-4">
                  <Field label="Monthly rent" error={show("price")}>
                    <input className="field num" inputMode="decimal" value={form.price} onChange={(e) => set("price")(e.target.value)} aria-invalid={!!show("price")} placeholder="e.g. 400000" />
                  </Field>
                  <Field label="Currency">
                    <select
                      className="field"
                      value={form.currency}
                      onChange={(e) => switchCurrency(e.target.value as "AMD" | "USD")}
                    >
                      <option value="AMD">AMD</option>
                      <option value="USD" disabled={!amdPerUsd}>USD</option>
                    </select>
                  </Field>
                </div>
                {meta.data.limits && (
                  <p className="text-xs text-muted">
                    Accepted range: {limitIn(meta.data.limits.rent_min_amd, form.currency, amdPerUsd)} to{" "}
                    {limitIn(meta.data.limits.rent_max_amd, form.currency, amdPerUsd)} per month.
                  </p>
                )}
                {rate && <RateNote rate={rate} />}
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

/** Where the rate came from, which day it is official for, and how fresh it is.
 *  The same snapshot the backend converted with, so the two cannot disagree. */
function RateNote({ rate }: { rate: ExchangeRate }) {
  return (
    <p className="text-xs text-muted">
      1 USD = <span className="num font-semibold">{rate.amd_per_usd}</span> AMD · {rate.source}
      {rate.effective_date ? ` · official for ${rate.effective_date}` : ""} ·{" "}
      <span className={rate.is_fresh ? "" : "text-coral"}>{rateFreshness(rate.status, rate.is_fresh)}</span>
      {rate.detail ? ` — ${rate.detail}` : ""}
    </p>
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
              <dd className="num mt-1 text-lg font-bold">{amd(m.validation.test.mae_amd)}</dd>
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
  const model = meta?.model;
  // The snapshot the backend used for this very response, not a second lookup.
  const rate = r.exchange_rate?.amd_per_usd ?? r.usd_rate_amd;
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
            {r.input.district} · {r.input.area_sqm} m²{r.input.rooms ? ` · ${r.input.rooms} rooms` : ""}
            {` · ${r.input.building_type ?? NOT_SPECIFIED}`}
          </p>
        </div>
        <p className="num mt-4 font-display text-5xl md:text-7xl">{amd(e.estimate_amd)}</p>
        {rate && <p className="num mt-1 text-paper/60">{usd(e.estimate_amd, rate)} per month</p>}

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
            <span>Low {amd(e.low_amd)}</span>
            <span>High {amd(e.high_amd)}</span>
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
            <Cell label="Advertised rent" value={amd(c.advertised_amd)} sub={r.input.currency === "USD" ? `${n(r.input.advertised_price)} USD entered` : undefined} />
            <Cell label="Difference from estimate" value={`${c.difference_amd > 0 ? "+" : ""}${amd(c.difference_amd)}`} />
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
            {model && <Row k="Test MAE / R²" v={`${amd(model.validation.test.mae_amd)} / ${model.validation.test.r2.toFixed(2)}`} />}
            <Row k="Building type used" v={r.input.building_type ?? NOT_SPECIFIED} />
            {r.exchange_rate && (
              <Row
                k="USD rate applied"
                v={`${r.exchange_rate.amd_per_usd} (${rateFreshness(r.exchange_rate.status, r.exchange_rate.is_fresh)})`}
              />
            )}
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
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b-2 border-navy text-xs uppercase tracking-wider text-slate">
              <tr>
                <th className="py-2 pr-3 font-semibold">Area</th>
                <th className="py-2 pr-3 font-semibold">Rooms</th>
                <th className="py-2 pr-3 font-semibold">Floor</th>
                <th className="py-2 pr-3 font-semibold">Building</th>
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
                  <td className="py-2.5 pr-3">{c.floor ? `${c.floor}${c.total_floors ? ` / ${c.total_floors}` : ""}` : "—"}</td>
                  <td className="py-2.5 pr-3 text-xs">{c.building_type ?? "—"}</td>
                  <td className="py-2.5 pr-3 text-right font-semibold">
                    {amd(c.rent_amd)}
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
