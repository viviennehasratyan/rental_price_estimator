import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useCurrency } from "../lib/currency";

const NAV = [
  { to: "/", label: "Home", end: true },
  { to: "/estimator", label: "Estimator" },
  { to: "/explorer", label: "Market Explorer" },
  { to: "/risk", label: "Listing Risk Analysis" },
  { to: "/about", label: "About" },
];

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <Link to="/" className="flex items-baseline gap-1.5" aria-label="RentScope Armenia home">
      <span className={`font-display text-2xl leading-none ${light ? "text-paper" : "text-navy"}`}>RentScope</span>
      <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-coral">Armenia</span>
    </Link>
  );
}

/** Switches the currency every figure in the app is shown in. */
export function CurrencySwitch({ className = "" }: { className?: string }) {
  const { currency, setCurrency, rate } = useCurrency();
  const title = rate
    ? `1 USD = ${rate.amd_per_usd.toLocaleString("en-US", { maximumFractionDigits: 2 })} AMD (${rate.source}, ${rate.effective_date ?? "date unknown"}, ${rate.status}, ${rate.is_fresh ? "fresh" : "stale"})`
    : "No exchange rate available; figures are shown in AMD";

  return (
    <div className={`flex items-center gap-px bg-white/15 ${className}`} role="group" aria-label="Display currency" title={title}>
      {(["AMD", "USD"] as const).map((c) => (
        <button
          key={c}
          type="button"
          onClick={() => setCurrency(c)}
          disabled={c === "USD" && !rate}
          aria-pressed={currency === c}
          className={`px-2.5 py-1 text-xs font-bold tracking-wider transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
            currency === c ? "bg-coral text-navy" : "bg-navy text-paper/70 hover:text-paper"
          }`}
        >
          {c}
        </button>
      ))}
    </div>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => {
    setOpen(false);
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-[2000] focus:bg-coral focus:p-2">
        Skip to content
      </a>
      <header className="sticky top-0 z-[1000] bg-navy text-paper">
        <div className="mx-auto flex max-w-[1320px] items-center justify-between gap-6 px-5 py-3.5 md:px-8">
          <Logo light />
          <nav className="hidden items-center gap-6 lg:flex" aria-label="Main">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  `text-sm transition-colors ${isActive ? "text-coral" : "text-paper/75 hover:text-paper"}`
                }
              >
                {n.label}
              </NavLink>
            ))}
            <CurrencySwitch />
            <Link to="/estimator" className="btn-primary text-sm !py-2">
              Estimate Fair Rent
            </Link>
          </nav>
          <div className="flex items-center gap-4 lg:hidden">
            <CurrencySwitch />
          <button
            className="text-sm font-semibold"
            aria-expanded={open}
            aria-controls="mobile-nav"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? "Close" : "Menu"}
          </button>
          </div>
        </div>
        {open && (
          <nav id="mobile-nav" className="border-t border-white/10 px-5 pb-5 lg:hidden" aria-label="Main mobile">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) => `block py-3 text-base ${isActive ? "text-coral" : "text-paper"}`}
              >
                {n.label}
              </NavLink>
            ))}
            <Link to="/estimator" className="btn-primary mt-2 inline-block text-sm">
              Estimate Fair Rent
            </Link>
          </nav>
        )}
      </header>

      <main id="main" className="flex-1">
        <Outlet />
      </main>

      <footer className="bg-navy text-paper/70">
        <div className="mx-auto grid max-w-[1320px] gap-8 px-5 py-12 md:grid-cols-[1.5fr_1fr_1fr] md:px-8">
          <div>
            <Logo light />
            <p className="mt-4 max-w-sm text-sm leading-relaxed">
              An academic project analysing Yerevan's residential rental market with real listing data and machine
              learning. Estimates are informational, not professional appraisals.
            </p>
          </div>
          <div className="text-sm">
            <p className="mb-3 font-semibold text-paper">Explore</p>
            {NAV.slice(1).map((n) => (
              <Link key={n.to} to={n.to} className="block py-1 hover:text-coral">
                {n.label}
              </Link>
            ))}
          </div>
          <div className="text-sm leading-relaxed">
            <p className="mb-3 font-semibold text-paper">Data</p>
            <p>Rental listings collected once, with permission, from Armenian listing sites (December 2026).</p>
            <p className="mt-2">District boundaries: Yerevan Municipality GIS.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
