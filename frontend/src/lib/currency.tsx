// The currency the app displays, and the single rate it converts with.
//
// Prices are stored, modelled and returned in AMD. The API reports the rate it
// used with the data on every response that carries money, and the app holds
// one copy of it here, so the estimator, the market statistics, the filters and
// the risk tables cannot drift apart or fall back to AMD on their own.

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type ExchangeRate } from "./api";
import { formatMoney, formatMoneyShort, formatPerSqm, type DisplayCurrency } from "./format";

export type { DisplayCurrency };

interface CurrencyState {
  currency: DisplayCurrency;
  setCurrency: (c: DisplayCurrency) => void;
  rate: ExchangeRate | null;
}

const CurrencyContext = createContext<CurrencyState>({
  currency: "AMD",
  setCurrency: () => {},
  rate: null,
});

export function CurrencyProvider({ children }: { children: ReactNode }) {
  const [currency, setCurrency] = useState<DisplayCurrency>("AMD");
  const [rate, setRate] = useState<ExchangeRate | null>(null);

  useEffect(() => {
    let live = true;
    api
      .meta()
      .then((m) => live && m.exchange_rate && setRate(m.exchange_rate))
      .catch(() => undefined); // pages report their own load errors
    const refresh = () => api.exchangeRate()
      .then(next => { if (live) setRate(next) })
      .catch(() => { if (live) setRate(prev => prev && {...prev, is_fresh: false, status: "cached"}) });
    const timer = window.setInterval(refresh, 60000);
    window.addEventListener("focus", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
      live = false;
    };
  }, []);

  const value = useMemo(() => ({ currency, setCurrency, rate }), [currency, rate]);
  return <CurrencyContext.Provider value={value}>{children}</CurrencyContext.Provider>;
}

export const useCurrency = () => useContext(CurrencyContext);

/** Formatters bound to the currency in force. */
export function useMoney() {
  const { currency, rate } = useCurrency();
  // Without a rate from the API there is nothing to convert with, so figures
  // stay in the currency they are stored in.
  const active: DisplayCurrency = rate ? currency : "AMD";
  const amdPerUsd = rate?.amd_per_usd ?? null;

  const money = useCallback((v: number | null | undefined) => formatMoney(v, active, amdPerUsd), [active, amdPerUsd]);
  /** The same figure in the other currency, for a secondary line. */
  const otherMoney = useCallback(
    (v: number | null | undefined) => formatMoney(v, active === "AMD" ? "USD" : "AMD", amdPerUsd),
    [active, amdPerUsd],
  );
  const moneyShort = useCallback((v: number | null | undefined) => formatMoneyShort(v, active, amdPerUsd), [active, amdPerUsd]);
  const perSqm = useCallback((v: number | null | undefined) => formatPerSqm(v, active, amdPerUsd), [active, amdPerUsd]);

  return useMemo(
    () => ({ currency: active, amdPerUsd, rate, money, otherMoney, moneyShort, perSqm }),
    [active, amdPerUsd, rate, money, otherMoney, moneyShort, perSqm],
  );
}
