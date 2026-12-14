const int = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export const amd = (v: number | null | undefined) => (v == null ? "—" : `${int.format(Math.round(v))} AMD`);
export const amdShort = (v: number | null | undefined) => {
  if (v == null) return "—";
  if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(2).replace(/\.?0+$/, "")}M AMD`;
  if (Math.abs(v) >= 1_000) return `${Math.round(v / 1_000)}K AMD`;
  return `${Math.round(v)} AMD`;
};
export const usd = (vAmd: number | null | undefined, rate: number | null | undefined) =>
  vAmd == null || !rate ? null : `≈ $${int.format(Math.round(vAmd / rate))}`;
export const n = (v: number | null | undefined) => (v == null ? "—" : int.format(v));
export const pct = (v: number | null | undefined, digits = 0) =>
  v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(digits)}%`;
export const perSqm = (v: number | null | undefined) => (v == null ? "—" : `${int.format(Math.round(v))} AMD/m²`);

export const featureLabel: Record<string, string> = {
  district: "District",
  area_sqm: "Total area",
  rooms: "Rooms",
  floor: "Floor",
  total_floors: "Building height",
  floor_ratio: "Floor position in building",
  building_type: "Building type",
  construction_type: "Construction material",
  is_new_build: "New build",
  renovation_condition: "Renovation condition",
};

/** The label used in the UI for "the listing does not say". */
export const NOT_SPECIFIED = "Not specified";

/** Convert a figure the app holds in AMD for display in the chosen currency.
 *  Conversion happens once, from the stored AMD value, so repeated switching
 *  never compounds a rounding error. */
export const toDisplay = (amdValue: number, currency: "AMD" | "USD", rate: number | null) =>
  currency === "USD" && rate ? amdValue / rate : amdValue;

/** The reverse, for a figure the user typed in the chosen currency. */
export const toAmd = (entered: number, currency: "AMD" | "USD", rate: number | null) =>
  currency === "USD" && rate ? entered * rate : entered;

/** A rent bound expressed in whatever currency is on screen. */
export const limitIn = (amdValue: number, currency: "AMD" | "USD", rate: number | null) => {
  const v = toDisplay(amdValue, currency, rate);
  return currency === "USD" ? `$${int.format(Math.round(v))}` : `${int.format(Math.round(v))} AMD`;
};

/** How current the published rate is, in words. */
export const rateFreshness = (status: string, isFresh: boolean) => {
  if (status === "dataset") return "historical reference rate";
  if (status === "cached") return isFresh ? "cached" : "cached, not refreshed recently";
  return "live";
};

export const categoryLabel: Record<string, string> = {
  unusually_high_price: "Unusually high rent",
  unusually_low_price: "Unusually low rent",
  inconsistent_information: "Inconsistent listing details",
  potential_duplicate: "Potential duplicate",
};
