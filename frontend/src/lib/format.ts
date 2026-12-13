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
};

export const categoryLabel: Record<string, string> = {
  unusually_high_price: "Unusually high rent",
  unusually_low_price: "Unusually low rent",
  inconsistent_information: "Inconsistent listing details",
  potential_duplicate: "Potential duplicate",
};
