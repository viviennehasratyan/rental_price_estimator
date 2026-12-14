import { ErrorState, Loading, SectionLabel } from "../components/States";
import { useMoney } from "../lib/currency";
import { api } from "../lib/api";
import { n } from "../lib/format";
import { useApi } from "../lib/useApi";

const STEPS = [
  ["Data collection", "Monthly apartment rentals in Yerevan were collected once, with written permission from each source, by the team's Python scrapers."],
  ["Data cleaning", "Records were parsed into one schema; listings without a usable price, area or district were set aside."],
  ["Normalization", "Districts mapped to Yerevan's 12 administrative districts, areas to m², and USD/EUR/RUB prices converted to AMD at a stored exchange rate."],
  ["Validation", "Duplicate URLs and IDs were checked, outliers investigated, and impossible values (floor above building height) rejected."],
  ["PostgreSQL storage", "Listings, properties, locations and price observations are stored in the team's PostgreSQL schema."],
  ["Model preparation", "Features: district, area, rooms, floor, building height and floor position, plus building characteristics where known. All eligible monthly rents were retained."],
  ["Model training", "Ridge regression, random forest, extra trees and gradient boosting were trained on the log of monthly rent."],
  ["Model evaluation", "Models were compared with grouped cross-validation; the winner was scored once on apartments it never saw."],
  ["Rental-price estimation", "The selected model returns an estimate and a calibrated range; inputs outside the data's range are refused."],
  ["Geographical analysis", "District statistics are computed live from the database and drawn on official district boundaries."],
];

export default function About() {
  const { money } = useMoney();
  const meta = useApi(() => api.meta(), []);
  const overview = useApi(() => api.overview(), []);
  const m = meta.data?.model;

  return (
    <div>
      <section className="mx-auto max-w-[1320px] px-5 py-12 md:px-8 md:py-16">
        <div className="grid gap-10 lg:grid-cols-[1fr_1fr]">
          <div>
            <SectionLabel>About &amp; Methodology</SectionLabel>
            <h1 className="mt-5 font-display text-4xl leading-tight md:text-5xl">How RentScope turns listings into estimates.</h1>
          </div>
          <div className="self-end text-slate">
            <p>
              RentScope Armenia is an <strong className="text-navy">academic project</strong> by a team of five
              university students. It is not a commercial service, and its estimates are informational only, not
              professional appraisals.
            </p>
          </div>
        </div>

        <ol className="mt-12 grid gap-px bg-line md:grid-cols-2">
          {STEPS.map(([t, d], i) => (
            <li key={t} className="grid grid-cols-[3rem_1fr] gap-3 bg-paper p-6">
              <span className="num font-display text-2xl text-coral">{String(i + 1).padStart(2, "0")}</span>
              <div>
                <h2 className="font-bold">{t}</h2>
                <p className="mt-1 text-sm text-slate">{d}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="bg-navy text-paper">
        <div className="mx-auto grid max-w-[1320px] gap-12 px-5 py-16 md:px-8 lg:grid-cols-2">
          <div>
            <SectionLabel light>Data sources in the dataset</SectionLabel>
            {overview.loading && <Loading />}
            {overview.error && <ErrorState message={overview.error} />}
            {overview.data && (
              <ul className="mt-6">
                {Object.entries(overview.data.sources).map(([s, c]) => (
                  <li key={s} className="flex justify-between border-b border-white/10 py-3">
                    <span className="font-display text-xl">{s}</span>
                    <span className="num text-paper/70">{n(c)} listings</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-xs text-paper/50">
              Collected once in December 2026. Landlord names and contact details were not collected. District
              boundaries: Yerevan Municipality GIS. Basemap: © OpenStreetMap contributors, © CARTO.
            </p>
          </div>
          <div>
            <SectionLabel light>Model evaluation</SectionLabel>
            {meta.loading && <Loading />}
            {m && (
              <>
                <p className="mt-6 text-sm text-paper/70">{m.validation.method}</p>
                <table className="mt-5 w-full text-sm num">
                  <thead>
                    <tr className="border-b border-white/30 text-left text-xs uppercase tracking-wider text-paper/60">
                      <th className="py-2 font-semibold">Model (cross-validation)</th>
                      <th className="py-2 text-right font-semibold">MAE</th>
                      <th className="py-2 text-right font-semibold">RMSE</th>
                      <th className="py-2 text-right font-semibold">R²</th>
                    </tr>
                  </thead>
                  <tbody>
                    {m.validation.cross_validation.map((r) => (
                      <tr key={r.model} className={`border-b border-white/10 ${r.model === m.algorithm ? "text-coral" : ""}`}>
                        <td className="py-2">{r.model}{r.model === m.algorithm ? " (selected)" : ""}</td>
                        <td className="py-2 text-right">{money(r.mae_amd)}</td>
                        <td className="py-2 text-right">{money(r.rmse_amd)}</td>
                        <td className="py-2 text-right">{r.r2.toFixed(3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="mt-8 grid grid-cols-2 gap-6 border-t border-white/15 pt-6 sm:grid-cols-4">
                  <Metric k="Test MAE" v={money(m.validation.test.mae_amd)} />
                  <Metric k="Test RMSE" v={money(m.validation.test.rmse_amd)} />
                  <Metric k="Test R²" v={m.validation.test.r2.toFixed(3)} />
                  <Metric k={`${Math.round(m.interval.level * 100)}% range coverage`} v={`${(m.interval.test_coverage * 100).toFixed(1)}%`} />
                </div>
                <p className="mt-5 text-xs text-paper/50">
                  Median-price baseline on the same test set: MAE {money(m.validation.median_baseline_test.mae_amd)}, R²{" "}
                  {m.validation.median_baseline_test.r2.toFixed(3)}. Trained on {n(m.data.rows_used)} listings
                  ({n(m.data.rows_excluded_as_extreme)} extreme rent-per-m² values excluded from fitting). Version{" "}
                  {m.model_version}.
                </p>
              </>
            )}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-[1320px] px-5 py-16 md:px-8">
        <SectionLabel>Building characteristics</SectionLabel>
        <div className="mt-6 grid gap-x-10 gap-y-4 text-slate md:grid-cols-2">
          <p>
            Each listing is classified from the words it actually uses — the structured construction field, the
            title, the description and the URL slug. Missing wording stays unknown: a listing that never says
            “նորակառույց” is not recorded as an old building. The standardized categories combine the construction
            material with new-build status, so one choice on the estimator carries both signals.
          </p>
          <p>
            The estimator offers only the categories the trained model has actually seen, each shown with how many
            training listings back it. No category carries a fixed premium: whatever a building type is worth is
            learned from the listings, and the model card reports what it added over the same model without it.
          </p>
        </div>
      </section>

      <section className="mx-auto max-w-[1320px] px-5 py-16 md:px-8">
        <SectionLabel>Currency</SectionLabel>
        <div className="mt-6 grid gap-x-10 gap-y-4 text-slate md:grid-cols-2">
          <p>
            Rents are stored, modelled and predicted in Armenian dram. US dollar figures are a display conversion
            made with the Central Bank of Armenia’s official published rate, refreshed every 15 minutes and shown
            with the date it is official for. The bank publishes once per business day, so a Friday rate is what you
            see over a weekend.
          </p>
          <p>
            Stored prices, price history and the model’s training target are never recalculated when the rate moves.
            A rent advertised last month stays the amount that was asked. If the bank cannot be reached the app
            keeps the last rate it fetched, then falls back to the reference rate the dataset was built with, and
            says on screen which one is in use.
          </p>
        </div>
      </section>

      <section className="mx-auto max-w-[1320px] px-5 py-16 md:px-8">
        <SectionLabel>Limitations</SectionLabel>
        <ul className="mt-6 grid gap-x-10 gap-y-4 text-slate md:grid-cols-2">
          <li>Estimates depend on the quality of the listings; asking prices are not signed contract prices.</li>
          <li>
            Building type is in the model, but unevenly: about four listings in five state one, and nearly all of
            those are new builds or stone buildings. Furniture and heating are not published at all.
          </li>
          <li>
            Renovation condition is carried end to end but almost never stated in the listings, so it is not offered
            as an input: a dropdown nobody could fill would suggest a precision the data does not have.
          </li>
          <li>Rental markets change; the data is a single collection from December 2026, so no trend is shown.</li>
          <li>Districts and apartment types with few comparable listings give less reliable estimates, or none.</li>
          <li>Statistical anomalies are not proof of fraud or of a deliberately misleading listing.</li>
          <li>Most records come from one source (List.am), so its coverage shapes the results.</li>
        </ul>
      </section>
    </div>
  );
}

function Metric({ k, v }: { k: string; v: string }) {
  return (
    <div>
      <p className="text-xs text-paper/60">{k}</p>
      <p className="num mt-1 text-lg font-bold">{v}</p>
    </div>
  );
}
