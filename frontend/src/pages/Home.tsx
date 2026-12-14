import { Link } from "react-router-dom";
import CityGlyph from "../components/CityGlyph";
import { ErrorState, Loading, SectionLabel } from "../components/States";
import { useMoney } from "../lib/currency";
import { api } from "../lib/api";
import { n } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function Home() {
  const { money, perSqm } = useMoney();
  const overview = useApi(() => api.overview(), []);
  const districts = useApi(() => api.districts(), []);
  const ranked = (districts.data?.districts ?? [])
    .filter((d) => d.sufficient)
    .sort((a, b) => (b.median_rent_per_sqm_amd ?? 0) - (a.median_rent_per_sqm_amd ?? 0));

  return (
    <>
      {/* Hero: asymmetric editorial split, real city shape on the right */}
      <section className="border-b border-line">
        <div className="mx-auto grid max-w-[1320px] gap-10 px-5 pb-14 pt-12 md:px-8 lg:grid-cols-[1.15fr_1fr] lg:pb-20 lg:pt-20">
          <div className="flex flex-col justify-between">
            <div>
              <SectionLabel>Yerevan rental market · December 2026 data</SectionLabel>
              <h1 className="mt-6 font-display text-[2.7rem] leading-[1.02] tracking-tight md:text-[4.4rem]">
                Understand the value of <em className="text-crimson">where you live.</em>
              </h1>
              <p className="mt-6 max-w-xl text-lg leading-relaxed text-slate">
                Explore Yerevan's rental market, compare neighborhoods, and discover whether an apartment is fairly
                priced using real rental-market data.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link to="/estimator" className="btn-primary">
                  Estimate Fair Rent
                </Link>
                <Link to="/explorer" className="btn-ghost text-navy">
                  Explore Yerevan
                </Link>
              </div>
            </div>
            <dl className="mt-12 grid grid-cols-2 gap-x-6 gap-y-5 border-t border-line pt-6 sm:grid-cols-3">
              {overview.loading && <Loading />}
              {overview.error && <ErrorState message={overview.error} onRetry={overview.reload} />}
              {overview.data && (
                <>
                  <Stat label="Usable rental listings" value={n(overview.data.listings)} />
                  <Stat label="Median monthly rent" value={money(overview.data.median_rent_amd)} />
                  <Stat label="Median rent per m²" value={perSqm(overview.data.median_rent_per_sqm_amd)} />
                </>
              )}
            </dl>
          </div>

          <figure className="relative">
            <div className="relative bg-white p-6 md:p-8">
              <CityGlyph rows={districts.data?.districts ?? []} className="mx-auto w-full max-w-[520px]" />
              <figcaption className="mt-5 flex items-end justify-between gap-4 border-t border-line pt-4 text-xs text-muted">
                <span>
                  12 administrative districts, shaded by median rent per m².
                  <br />
                  Darker = higher. Dashed grey = too few listings.
                </span>
                <Link to="/explorer" className="shrink-0 font-semibold text-navy underline underline-offset-4">
                  Open the map
                </Link>
              </figcaption>
            </div>
            {ranked.length > 0 && (
              <div className="absolute -left-4 -top-5 hidden w-56 bg-navy p-4 text-paper md:block">
                <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-coral">Highest median rent / m²</p>
                <p className="mt-2 font-display text-2xl">{ranked[0].district}</p>
                <p className="num text-sm text-paper/70">{perSqm(ranked[0].median_rent_per_sqm_amd)}</p>
              </div>
            )}
          </figure>
        </div>
      </section>

      {/* How it works: numbered editorial list */}
      <section className="mx-auto max-w-[1320px] px-5 py-20 md:px-8">
        <div className="grid gap-12 lg:grid-cols-[0.8fr_1.2fr]">
          <div>
            <SectionLabel>How it works</SectionLabel>
            <h2 className="mt-5 font-display text-4xl leading-tight">Three steps from an ad to an informed decision.</h2>
          </div>
          <ol className="divide-y divide-line border-y border-line">
            {[
              ["Enter apartment characteristics", "District, total area, rooms, floor and building height: the fields our sources reliably publish."],
              ["Analyze comparable rental-market data", "A model trained on the cleaned listings, plus the most similar apartments from the same district."],
              ["Receive an estimated fair monthly rent", "A central estimate, a calibrated range, and how the advertised price compares, with the reasons shown."],
            ].map(([t, d], i) => (
              <li key={t} className="grid grid-cols-[3.5rem_1fr] gap-4 py-7">
                <span className="font-display text-4xl text-coral">0{i + 1}</span>
                <div>
                  <h3 className="text-lg font-bold">{t}</h3>
                  <p className="mt-1.5 text-slate">{d}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Features: dark analytical band with a ranking instead of feature cards */}
      <section className="bg-navy text-paper">
        <div className="mx-auto grid max-w-[1320px] gap-14 px-5 py-20 md:px-8 lg:grid-cols-2">
          <div className="space-y-10">
            <SectionLabel light>What RentScope does</SectionLabel>
            <Feature to="/estimator" title="Fair Price Estimation" text="A regression model trained only on our cleaned Yerevan listings estimates the monthly rent for an apartment and shows its uncertainty." />
            <Feature to="/explorer" title="Yerevan Market Explorer" text="An interactive district map, side-by-side comparisons and price distributions, all computed live from the database." />
            <Feature to="/estimator" title="Comparable Apartments" text="The closest listings by district, size, rooms and floor, so every estimate can be checked against real ads." />
            <Feature to="/risk" title="Rental Price Anomaly Detection" text="Statistical checks flag listings with unusual prices, inconsistent details or likely duplicates for further review." />
          </div>
          <div>
            <p className="text-[11px] font-bold uppercase tracking-[0.22em] text-coral">Districts by median rent per m²</p>
            {districts.loading && <Loading />}
            {districts.error && <ErrorState message={districts.error} onRetry={districts.reload} />}
            <ol className="mt-6">
              {ranked.map((d, i) => (
                <li key={d.district} className="grid grid-cols-[2rem_1fr_auto] items-baseline gap-3 border-b border-white/10 py-3">
                  <span className="num text-sm text-paper/40">{i + 1}</span>
                  <span className="font-display text-xl">{d.district}</span>
                  <span className="num text-sm text-paper/80">{perSqm(d.median_rent_per_sqm_amd)}</span>
                </li>
              ))}
            </ol>
            {districts.data && (
              <p className="mt-4 text-xs text-paper/50">
                {(() => {
                  const left = districts.data.districts.filter((d) => !d.sufficient);
                  return left.length
                    ? `${left.map((d) => d.district).join(", ")} ${left.length === 1 ? "is" : "are"} left out: fewer than ${districts.data.min_district_records} listings.`
                    : "";
                })()}
              </p>
            )}
          </div>
        </div>
      </section>

      {/* Market overview */}
      <section className="mx-auto max-w-[1320px] px-5 py-20 md:px-8">
        <SectionLabel>Market overview</SectionLabel>
        {overview.data && (
          <div className="mt-8 grid gap-px bg-line sm:grid-cols-2 lg:grid-cols-3">
            <Big label="Total rental records in the database" value={n(overview.data.raw_rent_records)} />
            <Big label="Usable monthly rent records" value={n(overview.data.listings)} />
            <Big label="Districts covered" value={n(overview.data.districts_covered)} />
            <Big label="Median monthly rent" value={money(overview.data.median_rent_amd)} />
            <Big label="Average monthly rent" value={money(overview.data.mean_rent_amd)} />
            <Big label="Median monthly rent per m²" value={perSqm(overview.data.median_rent_per_sqm_amd)} />
          </div>
        )}
        {overview.loading && <Loading />}
        {overview.error && <ErrorState message={overview.error} onRetry={overview.reload} />}
      </section>

      <section className="bg-coral">
        <div className="mx-auto flex max-w-[1320px] flex-col items-start justify-between gap-6 px-5 py-14 md:flex-row md:items-center md:px-8">
          <h2 className="max-w-2xl font-display text-3xl leading-tight text-navy md:text-4xl">
            Understand the rental market before making your decision.
          </h2>
          <Link to="/estimator" className="rounded bg-navy px-6 py-3.5 font-bold text-paper hover:bg-deep">
            Start Estimating
          </Link>
        </div>
      </section>
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="num mt-1 text-xl font-bold">{value}</dd>
    </div>
  );
}

function Big({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-paper p-6">
      <p className="text-sm text-muted">{label}</p>
      <p className="num mt-3 font-display text-3xl">{value}</p>
    </div>
  );
}

function Feature({ to, title, text }: { to: string; title: string; text: string }) {
  return (
    <Link to={to} className="group block border-l-2 border-white/15 pl-5 transition-colors hover:border-coral">
      <h3 className="font-display text-2xl group-hover:text-coral">{title}</h3>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-paper/70">{text}</p>
    </Link>
  );
}
