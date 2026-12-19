import { useState, type FormEvent } from "react";
import { ErrorState, Loading, SectionLabel } from "../components/States";
import { useCurrency, useMoney } from "../lib/currency";
import { api, type AnalyzeResult, type RentLimits } from "../lib/api";
import { categoryLabel, n, pct, convertPriceInput } from "../lib/format";
import { useApi } from "../lib/useApi";

const CATS = ["", "unusually_high_price", "unusually_low_price", "inconsistent_information", "potential_duplicate"];

export default function Risk() {
  const { money } = useMoney();
  const [category, setCategory] = useState("unusually_high_price");
  const [district, setDistrict] = useState("");
  const meta = useApi(() => api.meta(), []);
  const list = useApi(() => api.anomalies({ category: category || undefined, district: district || undefined, limit: 40 }), [category, district]);

  return (
    <div className="mx-auto max-w-[1320px] px-5 py-12 md:px-8 md:py-16">
      <div className="grid gap-10 lg:grid-cols-[1.2fr_1fr]">
        <div>
          <SectionLabel>Listing Risk Analysis</SectionLabel>
          <h1 className="mt-5 font-display text-4xl leading-tight md:text-5xl">Listings that stand out from the market.</h1>
          <p className="mt-4 max-w-2xl text-slate">
            Statistical checks compare each listing with similar apartments: same district and the same number of
            rooms. A flag means "unusual pricing detected — further review recommended". It is not an accusation of
            fraud, and many flags have ordinary explanations such as luxury finishes or data-entry errors.
          </p>
        </div>
        {list.data && (
          <dl className="grid grid-cols-2 gap-px self-end bg-line">
            {Object.entries(categoryLabel).map(([k, label]) => (
              <button key={k} onClick={() => setCategory(k)} className={`p-4 text-left ${category === k ? "bg-navy text-paper" : "bg-paper hover:bg-white"}`}>
                <dt className={`text-xs ${category === k ? "text-paper/70" : "text-muted"}`}>{label}</dt>
                <dd className="num mt-1 text-2xl font-bold">{n(list.data?.counts[k] ?? 0)}</dd>
              </button>
            ))}
            <p className="col-span-2 bg-paper p-3 text-xs text-muted">Out of {n(list.data.total_listings)} listings checked.</p>
          </dl>
        )}
      </div>

      <CheckListing types={meta.data?.building_types.map(o => o.value) ?? []} districts={meta.data?.districts.map((d) => d.name) ?? []} limits={meta.data?.limits} />

      <section className="mt-16">
        <div className="flex flex-wrap items-end gap-4 border-y border-line py-4">
          <label className="text-sm">
            <span className="mb-1 block font-semibold">Category</span>
            <select className="field !w-64" value={category} onChange={(e) => setCategory(e.target.value)}>
              {CATS.map((c) => (
                <option key={c} value={c}>{c ? categoryLabel[c] : "All categories"}</option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-semibold">District</span>
            <select className="field !w-52" value={district} onChange={(e) => setDistrict(e.target.value)}>
              <option value="">All districts</option>
              {meta.data?.districts.map((d) => (
                <option key={d.name} value={d.name}>{d.name}</option>
              ))}
            </select>
          </label>
          {list.data && <p className="ml-auto pb-2.5 text-sm text-muted num">{n(list.data.total_matching)} flagged · largest deviations first · showing up to 40</p>}
        </div>
        {list.loading && <Loading />}
        {list.error && <ErrorState message={list.error} onRetry={list.reload} />}
        {list.data && list.data.records.length === 0 && <p className="py-8 text-sm text-slate">No listings are flagged for this selection.</p>}
        {list.data && list.data.records.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-sm">
              <thead>
                <tr className="border-b-2 border-navy text-left text-xs uppercase tracking-wider text-slate">
                  <th className="py-2 pr-3 font-semibold">Listing</th>
                  <th className="py-2 pr-3 font-semibold">District</th>
                  <th className="py-2 pr-3 font-semibold">Apartment</th>
                  <th className="py-2 pr-3 text-right font-semibold">Asking rent</th>
                  <th className="py-2 pr-3 text-right font-semibold">Comparable market</th>
                  <th className="py-2 pr-3 text-right font-semibold">Deviation</th>
                  <th className="py-2 pr-3 font-semibold">Reason · method</th>
                  <th className="py-2 font-semibold">Review</th>
                </tr>
              </thead>
              <tbody className="num">
                {list.data.records.map((r) => (
                  <tr key={`${r.listing_id}-${r.category}`} className="border-b border-line align-top">
                    <td className="py-3 pr-3">
                      #{r.listing_id}
                      <span className="block text-xs text-muted">
                        {r.listing_url ? <a className="underline" href={r.listing_url} target="_blank" rel="noreferrer">{r.source}</a> : r.source}
                      </span>
                    </td>
                    <td className="py-3 pr-3">{r.district}</td>
                    <td className="py-3 pr-3">{r.area_sqm} m² · {r.rooms ?? "?"} rm</td>
                    <td className="py-3 pr-3 text-right font-semibold">{money(r.asking_rent_amd)}</td>
                    <td className="py-3 pr-3 text-right">{money(r.market_rent_amd)}</td>
                    <td className={`py-3 pr-3 text-right font-semibold ${r.deviation_pct != null && r.deviation_pct > 0 ? "text-crimson" : "text-slate"}`}>{pct(r.deviation_pct)}</td>
                    <td className="max-w-xs py-3 pr-3 font-sans">
                      <span className="font-semibold">{categoryLabel[r.category]}</span>: {r.reason}
                      <span className="block text-xs text-muted">{r.method}</span>
                    </td>
                    <td className="py-3 text-xs text-muted">{r.review_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-xs text-muted">
              Comparable market rent = median rent per m² of listings with the same district and room count × this
              listing's area. Groups with fewer than 10 listings are not price-checked.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}

function CheckListing({ types, districts, limits }: { types: string[]; districts: string[]; limits?: RentLimits }) {
  const { money, perSqm } = useMoney();
  const { currency, setCurrency, rate } = useCurrency();
  const [f, setF] = useState({ building: "", district: "", area: "", rooms: "", price: "" });

  const [priceCurrency, setPriceCurrency] =
    useState<"AMD" | "USD">("AMD");

  const displayPrice = convertPriceInput(
    f.price, priceCurrency, currency,
    rate?.amd_per_usd ?? null
  );
  const [res, setRes] = useState<AnalyzeResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    const area = Number(f.area), rooms = Number(f.rooms), price = Number(f.price);
    if (!f.district || !(area > 0) || !(rooms >= 1) || !Number.isInteger(rooms) || !(price > 0)) {
      setErr("Fill in district, a positive area, a whole number of rooms and a positive price.");
      return;
    }
    // The same rent band the API enforces, in the currency being typed in.
    const perUsd = priceCurrency === "USD" && rate ? rate.amd_per_usd : 1;
    const priceAmd = price * perUsd;
    if (limits && (priceAmd < limits.rent_min_amd || priceAmd > limits.rent_max_amd)) {
      setErr(`A monthly rent of ${money(priceAmd)} is not plausible; check the amount and the currency.`);
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      setRes(await api.analyze({ building_type: f.building || null, district: f.district, area_sqm: area, rooms, asking_price: price, currency: priceCurrency }));
    } catch (e2) {
      setErr((e2 as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const tone = res && { unusually_high: "text-crimson", unusually_low: "text-slate", typical: "text-navy", insufficient_data: "text-slate" }[res.assessment];
  const title = res && {
    unusually_high: "Unusual pricing detected — further review recommended",
    unusually_low: "Unusually low pricing detected — further review recommended",
    typical: "Within the usual range for similar listings",
    insufficient_data: "Not enough comparable listings",
  }[res.assessment];

  return (
    <section className="mt-14 grid gap-8 bg-deep p-6 text-paper md:p-10 lg:grid-cols-[1fr_1fr]">
      <form onSubmit={submit} noValidate>
        <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-coral">Check a listing</p>
        <p className="mt-3 font-display text-2xl">Is an asking price unusual for its group?</p>
        <div className="mt-6 grid grid-cols-2 gap-3 text-navy">
          <select aria-label="District" className="field col-span-2" value={f.district} onChange={(e) => setF({ ...f, district: e.target.value })}>
            <option value="">District</option>
            {districts.map((d) => <option key={d}>{d}</option>)}
          </select>
          <select aria-label="Building type" className="field col-span-2" value={f.building} onChange={e => setF({...f, building: e.target.value})}>
            <option value="">Building type · Not specified</option>
            {types.map(t => <option key={t}>{t}</option>)}
          </select>
          <input aria-label="Area in square metres" className="field num" placeholder="Area, m²" inputMode="decimal" value={f.area} onChange={(e) => setF({ ...f, area: e.target.value })} />
          <input aria-label="Rooms" className="field num" placeholder="Rooms" inputMode="numeric" value={f.rooms} onChange={(e) => setF({ ...f, rooms: e.target.value })} />
          <input aria-label="Monthly asking rent" className="field num" placeholder={`Monthly rent, ${currency}`} inputMode="decimal" value={displayPrice} onChange={(e) => {
      setPriceCurrency(currency);
      setF({ ...f, price: e.target.value });
    }} />
          <select aria-label="Currency for prices" className="field" value={currency} onChange={(e) => setCurrency(e.target.value as "AMD" | "USD")}>
            <option value="AMD">AMD</option>
            <option value="USD" disabled={!rate}>USD</option>
          </select>
        </div>
        {err && <p className="mt-3 text-sm text-coral">{err}</p>}
        <button className="btn-primary mt-5" disabled={busy}>{busy ? "Checking…" : "Check price"}</button>
      </form>
      <div className="bg-paper p-6 text-navy">
        {!res && <p className="text-sm text-slate">The result compares the asking rent per m² with listings that share the district and room count.</p>}
        {res && (
          <div>
            <p className={`font-display text-2xl ${tone}`}>{title}</p>
            {res.assessment === "insufficient_data" ? (
              <p className="mt-3 text-sm text-slate">{res.message} ({res.group_size} found)</p>
            ) : (
              <dl className="mt-5 grid grid-cols-2 gap-4 text-sm num">
                <div><dt className="text-muted">Asking rent</dt><dd className="font-bold">{money(res.asking_rent_amd)}</dd></div>
                <div><dt className="text-muted">Comparable market rent</dt><dd className="font-bold">{money(res.market_rent_amd)}</dd></div>
                <div><dt className="text-muted">Deviation</dt><dd className="font-bold">{pct(res.deviation_pct)}</dd></div>
                <div><dt className="text-muted">Usual range per m²</dt><dd className="font-bold">{perSqm(res.typical_low_per_sqm_amd)} – {perSqm(res.typical_high_per_sqm_amd)}</dd></div>
                <p className="col-span-2 text-xs text-muted">{res.method}{res.building_type_used && " · " + res.building_type_used} · {n(res.group_size)} listings in the group.</p>
                {res.warnings?.map((w) => (
                  <p key={w} className="col-span-2 border-l-2 border-coral pl-3 text-xs text-slate">{w}</p>
                ))}
              </dl>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
