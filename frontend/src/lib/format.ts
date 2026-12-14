const int = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const cents = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export type DisplayCurrency = "AMD" | "USD";

// Every price the API returns is in AMD. These helpers are the only place a
// figure is converted for display, so a page cannot show a mix of currencies.
// Use them through useMoney() (lib/currency.tsx), which supplies the currency
// in force and the one rate the API reported with the data.
const inUsd = (currency: DisplayCurrency, rate: number | null | undefined): rate is number =>
  currency === "USD" && !!rate && rate > 0;

export const formatMoney = (vAmd: number | null | undefined, currency: DisplayCurrency = "AMD", rate?: number | null) => {
  if (vAmd == null) return "—";
  if (!inUsd(currency, rate)) return `${int.format(Math.round(vAmd))} AMD`;
  const v = Math.round(vAmd / rate);
  return `${v < 0 ? "-" : ""}$${int.format(Math.abs(v))}`;
};

export const formatMoneyShort = (vAmd: number | null | undefined, currency: DisplayCurrency = "AMD", rate?: number | null) => {
  if (vAmd == null) return "—";
  const v = inUsd(currency, rate) ? vAmd / rate : vAmd;
  const unit = inUsd(currency, rate) ? "$" : "";
  const suffix = inUsd(currency, rate) ? "" : " AMD";
  if (Math.abs(v) >= 1_000_000) return `${unit}${(v / 1_000_000).toFixed(2).replace(/\.?0+$/, "")}M${suffix}`;
  if (Math.abs(v) >= 1_000) return `${unit}${Math.round(v / 1_000)}K${suffix}`;
  return `${unit}${Math.round(v)}${suffix}`;
};

export const formatPerSqm = (vAmd: number | null | undefined, currency: DisplayCurrency = "AMD", rate?: number | null) => {
  if (vAmd == null) return "—";
  if (inUsd(currency, rate)) {
    const v = vAmd / rate;
    return `$${(v < 100 ? cents : int).format(v)}/m²`;
  }
  return `${int.format(Math.round(vAmd))} AMD/m²`;
};

/** The rent band the API accepts: bounds in the currency being typed in, with
 *  labels formatted from the stored AMD figures. Keep the two apart - the
 *  labels convert, the bounds are already converted. */
export function priceBand(
  limits: { rent_min_amd: number; rent_max_amd: number } | undefined,
  currency: DisplayCurrency,
  rate: number | null,
) {
  if (!limits) return null;
  const perUnit = inUsd(currency, rate) ? rate : 1;
  return {
    min: limits.rent_min_amd / perUnit,
    max: limits.rent_max_amd / perUnit,
    minLabel: inUsd(currency, rate)
      ? "$" + (Math.ceil(limits.rent_min_amd * 100 / perUnit) / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })
      : formatMoney(limits.rent_min_amd, currency, rate),
    maxLabel: inUsd(currency, rate)
      ? "$" + (Math.floor(limits.rent_max_amd * 100 / perUnit) / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })
      : formatMoney(limits.rent_max_amd, currency, rate),
  };
}

export const n = (v: number | null | undefined) => (v == null ? "—" : int.format(v));
export const pct = (v: number | null | undefined, digits = 0) =>
  v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(digits)}%`;

export const featureLabel: Record<string, string> = {
  building_type: "Building type",
  construction_type: "Construction",
  is_new_build: "New build",
  renovation_condition: "Renovation",
  district: "District",
  area_sqm: "Total area",
  rooms: "Rooms",
  floor: "Floor",
  total_floors: "Building height",
  floor_ratio: "Floor position in building",
};

export const categoryLabel: Record<string, string> = {
  unusually_high_price: "Unusually high rent",
  unusually_low_price: "Unusually low rent",
  inconsistent_information: "Inconsistent listing details",
  potential_duplicate: "Potential duplicate",
};


export function convertPriceInput(
  value: string,
  from: DisplayCurrency,
  to: DisplayCurrency,
  rate: number | null,
): string {
  if (!value.trim() || from === to) return value;

  const amount = Number(value);

  if (!Number.isFinite(amount)) return value;
  if (rate == null || !Number.isFinite(rate) || rate <= 0) {
    return value;
  }

  const converted =
    from === "USD" ? amount * rate : amount / rate;

  return String(Number(converted.toFixed(2)));
}
