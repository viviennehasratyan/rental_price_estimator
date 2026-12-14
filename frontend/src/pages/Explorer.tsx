import { useCallback, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Histogram } from "../components/Charts";
import { Empty, ErrorState, Loading, SectionLabel } from "../components/States";
import YerevanMap from "../components/YerevanMap";
import { useMoney } from "../lib/currency";
import { api, type DistrictRow } from "../lib/api";
import { SERIES } from "../lib/colors";
import { n } from "../lib/format";
import { useApi } from "../lib/useApi";

type Sort = "median_rent_amd" | "median_rent_per_sqm_amd" | "listings";
const ROOM_OPTS = ["", "1", "2", "3", "4+"];

export default function Explorer() {
  const { money, perSqm, currency } = useMoney();
  const [rooms, setRooms] = useState("");
  const [minArea, setMinArea] = useState("");
  const [maxArea, setMaxArea] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [sort, setSort] = useState<Sort>("median_rent_per_sqm_amd");
  const filters = { rooms: rooms || undefined, min_area: minArea ? Number(minArea) : null, max_area: maxArea ? Number(maxArea) : null };
  const key = JSON.stringify(filters);

  const districts = useApi(() => api.districts(filters), [key]);
  const focus = selected[selected.length - 1];
  const detail = useApi(() => (focus ? api.district(focus, filters) : Promise.resolve(null)), [focus, key]);
  const cityDist = useApi(() => api.distribution(), []);
  const trends = useApi(() => api.trends(), []);

  const toggle = useCallback(
    (d: string) => setSelected((s) => (s.includes(d) ? s.filter((x) => x !== d) : [...s, d].slice(-4))),
    [],
  );

  const rows = districts.data?.districts ?? [];
  const sorted = useMemo(() => [...rows].sort((a, b) => (b[sort] ?? -1) - (a[sort] ?? -1)), [rows, sort]);
  const compared = selected.map((d) => rows.find((r) => r.district === d)).filter(Boolean) as DistrictRow[];
  const reset = () => {
    setRooms("");
    setMinArea("");
    setMaxArea("");
    setSelected([]);
  };

  return (
    <div>
      <section className="mx-auto max-w-[1320px] px-5 pt-12 md:px-8 md:pt-16">
        <div className="grid items-end gap-6 lg:grid-cols-[1fr_auto]">
          <div>
            <SectionLabel>Market Explorer</SectionLabel>
            <h1 className="mt-5 max-w-3xl font-display text-4xl leading-tight md:text-5xl">An atlas of Yerevan rents, district by district.</h1>
          </div>
          <p className="max-w-sm text-sm text-slate">
            Click districts on the map to open their figures; pick up to four to compare. Every number is computed from
            the listings in the database.
          </p>
        </div>

        <div className="mt-8 flex flex-wrap items-end gap-4 border-y border-line py-4">
          <label className="text-sm">
            <span className="mb-1 block font-semibold">Rooms</span>
            <select className="field !w-32" value={rooms} onChange={(e) => setRooms(e.target.value)}>
              {ROOM_OPTS.map((r) => (
                <option key={r} value={r}>{r ? `${r} rooms` : "Any"}</option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-semibold">Min area, m²</span>
            <input className="field num !w-28" inputMode="numeric" value={minArea} onChange={(e) => setMinArea(e.target.value.replace(/[^\d.]/g, ""))} />
          </label>
          <label className="text-sm">
            <span className="mb-1 block font-semibold">Max area, m²</span>
            <input className="field num !w-28" inputMode="numeric" value={maxArea} onChange={(e) => setMaxArea(e.target.value.replace(/[^\d.]/g, ""))} />
          </label>
          <button onClick={reset} className="pb-2.5 text-sm font-semibold underline underline-offset-4">Reset</button>
          <p className="ml-auto pb-2.5 text-sm text-muted num">
            {districts.data ? `${n(districts.data.total_listings)} listings in selection · currency: ${currency}` : ""}
          </p>
        </div>
      </section>

      <section className="mx-auto grid max-w-[1320px] gap-0 px-5 md:px-8 lg:grid-cols-[1fr_380px]">
        <div className="min-w-0">
          {districts.error && <ErrorState message={districts.error} onRetry={districts.reload} />}
          <YerevanMap rows={rows} selected={selected} onSelect={toggle} height="min(640px, 70vh)" />
        </div>
        <aside className="bg-navy p-6 text-paper md:p-7">
          {!focus && (
            <div>
              <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-coral">District panel</p>
              <p className="mt-4 font-display text-2xl leading-snug">Select a district on the map.</p>
              {districts.data?.city_median_rent_per_sqm_amd && (
                <p className="mt-6 text-sm text-paper/70">
                  City median for this selection: <span className="num font-semibold text-paper">{perSqm(districts.data.city_median_rent_per_sqm_amd)}</span>
                </p>
              )}
            </div>
          )}
          {focus && detail.loading && <Loading />}
          {focus && detail.error && <ErrorState message={detail.error} />}
          {focus && detail.data && (
            <div>
              <div className="flex items-start justify-between gap-3">
                <h2 className="font-display text-3xl">{detail.data.district}</h2>
                <button className="text-xs text-paper/60 underline" onClick={() => setSelected((s) => s.filter((x) => x !== focus))}>
                  Deselect
                </button>
              </div>
              {!detail.data.sufficient && (
                <p className="mt-3 border-l-2 border-coral pl-3 text-sm text-paper/80">
                  Only {detail.data.listings} listings match. Figures below are shown for transparency but are not reliable.
                </p>
              )}
              {detail.data.listings > 0 ? (
                <dl className="mt-5 grid grid-cols-2 gap-x-4 gap-y-4 text-sm">
                  <PanelStat k="Listings" v={n(detail.data.listings)} />
                  <PanelStat k="Median area" v={`${n(detail.data.median_area_sqm)} m²`} />
                  <PanelStat k="Median rent" v={money(detail.data.median_rent_amd)} />
                  <PanelStat k="Average rent" v={money(detail.data.mean_rent_amd)} />
                  <PanelStat k="Median rent per m²" v={perSqm(detail.data.median_rent_per_sqm_amd)} />
                  <PanelStat k="Middle 50% of rents" v={`${money(detail.data.p25_rent_amd)} – ${money(detail.data.p75_rent_amd)}`} />
                </dl>
              ) : (
                <p className="mt-4 text-sm text-paper/70">No listings match these filters.</p>
              )}
              {detail.data.listings > 0 && (
                <div className="mt-6 bg-paper p-3 text-navy">
                  <p className="mb-1 text-xs font-semibold">Monthly rent distribution (AMD)</p>
                  <Histogram bins={detail.data.rent_histogram} unit="AMD" color="#242E49" />
                </div>
              )}
            </div>
          )}
        </aside>
      </section>

      {compared.length >= 2 && (
        <section className="mx-auto max-w-[1320px] px-5 pt-14 md:px-8">
          <SectionLabel>Comparing {compared.length} districts</SectionLabel>
          <div className="mt-6 grid gap-8 lg:grid-cols-[1fr_1fr]">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[480px] text-sm">
                <thead>
                  <tr className="border-b-2 border-navy text-left text-xs uppercase tracking-wider text-slate">
                    <th className="py-2 font-semibold">Metric</th>
                    {compared.map((c, i) => (
                      <th key={c.district} className="py-2 text-right font-semibold text-navy">
                        <span className="mr-1.5 inline-block h-2 w-2 rounded-full align-middle" style={{ background: SERIES[i] }} />
                        {c.district}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="num">
                  {([
                    ["Median rent", (r: DistrictRow) => money(r.median_rent_amd)],
                    ["Average rent", (r: DistrictRow) => money(r.mean_rent_amd)],
                    ["Median rent per m²", (r: DistrictRow) => perSqm(r.median_rent_per_sqm_amd)],
                    ["Listings", (r: DistrictRow) => n(r.listings)],
                    ["Median area", (r: DistrictRow) => `${n(r.median_area_sqm)} m²`],
                  ] as const).map(([label, f]) => (
                    <tr key={label} className="border-b border-line">
                      <td className="py-2.5 text-slate">{label}</td>
                      {compared.map((c) => (
                        <td key={c.district} className="py-2.5 text-right font-semibold">{f(c)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-xs text-muted">Differences describe listing prices, not which district is better to live in.</p>
            </div>
            <div className="bg-white p-4">
              <p className="mb-2 text-sm font-semibold">Median rent per m² (AMD / month)</p>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={compared.map((c) => ({ name: c.district, value: Math.round(c.median_rent_per_sqm_amd ?? 0) }))}>
                  <CartesianGrid vertical={false} stroke="#E3DDD7" />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} width={48} />
                  <Tooltip formatter={(v) => perSqm(Number(v))} />
                  <Bar dataKey="value" name="Median rent per m²">
                    {compared.map((c, i) => (
                      <Cell key={c.district} fill={SERIES[i]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>
      )}

      <section className="mx-auto max-w-[1320px] px-5 py-14 md:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionLabel>All districts</SectionLabel>
          <label className="text-sm">
            <span className="mr-2 text-slate">Sort by</span>
            <select className="field !inline-block !w-auto" value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
              <option value="median_rent_per_sqm_amd">Median rent per m²</option>
              <option value="median_rent_amd">Median rent</option>
              <option value="listings">Listing count</option>
            </select>
          </label>
        </div>
        {districts.loading && <Loading />}
        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b-2 border-navy text-left text-xs uppercase tracking-wider text-slate">
                <th className="py-2 font-semibold">District</th>
                <SortTh label="Median rent" active={sort === "median_rent_amd"} onClick={() => setSort("median_rent_amd")} />
                <SortTh label="Median per m²" active={sort === "median_rent_per_sqm_amd"} onClick={() => setSort("median_rent_per_sqm_amd")} />
                <SortTh label="Listings" active={sort === "listings"} onClick={() => setSort("listings")} />
                <th className="py-2 text-right font-semibold">Median area</th>
              </tr>
            </thead>
            <tbody className="num">
              {sorted.map((r) => (
                <tr
                  key={r.district}
                  className={`cursor-pointer border-b border-line hover:bg-white ${selected.includes(r.district) ? "bg-white" : ""}`}
                  onClick={() => toggle(r.district)}
                >
                  <td className="py-2.5 font-semibold">
                    {r.district}
                    {!r.sufficient && <span className="ml-2 text-xs font-normal text-muted">insufficient data</span>}
                  </td>
                  <td className="py-2.5 text-right">{money(r.median_rent_amd)}</td>
                  <td className="py-2.5 text-right">{perSqm(r.median_rent_per_sqm_amd)}</td>
                  <td className="py-2.5 text-right">{n(r.listings)}</td>
                  <td className="py-2.5 text-right">{r.median_area_sqm ? `${n(r.median_area_sqm)} m²` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-white">
        <div className="mx-auto max-w-[1320px] px-5 py-14 md:px-8">
          <SectionLabel>City-wide distributions</SectionLabel>
          {cityDist.loading && <Loading />}
          {cityDist.error && <ErrorState message={cityDist.error} onRetry={cityDist.reload} />}
          {cityDist.data && (
            <div className="mt-6 grid gap-10 lg:grid-cols-3">
              <div>
                <p className="text-sm font-semibold">Monthly rent (AMD)</p>
                <p className="text-xs text-muted">Top 2% grouped in the last bar</p>
                <Histogram bins={cityDist.data.rent_histogram} unit="AMD" />
              </div>
              <div>
                <p className="text-sm font-semibold">Monthly rent per m² (AMD)</p>
                <p className="text-xs text-muted">Top 2% grouped in the last bar</p>
                <Histogram bins={cityDist.data.rent_per_sqm_histogram} unit="AMD/m²" color="#54162B" />
              </div>
              <div>
                <p className="text-sm font-semibold">Median rent by room count</p>
                <p className="text-xs text-muted">AMD per month, all districts</p>
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={cityDist.data.rooms.map((r) => ({ name: `${r.rooms} rm`, rent: Math.round(r.median_rent_amd ?? 0), listings: r.listings }))}>
                    <CartesianGrid vertical={false} stroke="#E3DDD7" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} width={52} tickFormatter={(v) => `${Math.round(v / 1000)}K`} />
                    <Tooltip formatter={(v, name) => (name === "Median rent" ? money(Number(v)) : v)} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="rent" name="Median rent" fill="#181A2F" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
          <div className="mt-12">
            <SectionLabel>Historical trends</SectionLabel>
            {trends.data && !trends.data.available && <div className="mt-4"><Empty>Historical analysis is unavailable. {trends.data.reason}</Empty></div>}
          </div>
        </div>
      </section>
    </div>
  );
}

function PanelStat({ k, v }: { k: string; v: string }) {
  return (
    <div>
      <dt className="text-xs text-paper/55">{k}</dt>
      <dd className="num mt-0.5 font-semibold">{v}</dd>
    </div>
  );
}

function SortTh({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <th className="py-2 text-right font-semibold" aria-sort={active ? "descending" : "none"}>
      <button onClick={onClick} className={`uppercase tracking-wider ${active ? "text-navy underline underline-offset-4" : ""}`}>
        {label} {active ? "↓" : ""}
      </button>
    </th>
  );
}
