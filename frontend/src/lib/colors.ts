// Sequential scale for rent per sqm, built from the approved palette:
// warm off-white -> coral -> crimson -> burgundy.
export const SCALE = ["#F3E4D9", "#F9C3A6", "#FDA481", "#D9583F", "#B4182D", "#54162B"];
export const INSUFFICIENT = "#D9D4CF";

/** Quantile breaks computed from the actual district values. */
export function breaks(values: number[], classes = SCALE.length): number[] {
  const v = [...values].sort((a, b) => a - b);
  if (v.length === 0) return [];
  const out: number[] = [];
  for (let i = 1; i < classes; i++) {
    const idx = (i / classes) * (v.length - 1);
    const lo = Math.floor(idx);
    const hi = Math.ceil(idx);
    out.push(v[lo] + (v[hi] - v[lo]) * (idx - lo));
  }
  return out;
}

export function colorFor(value: number | null | undefined, b: number[]): string {
  if (value == null) return INSUFFICIENT;
  let i = 0;
  while (i < b.length && value > b[i]) i++;
  return SCALE[Math.min(i, SCALE.length - 1)];
}

export const SERIES = ["#181A2F", "#FDA481", "#B4182D", "#37415C", "#54162B"];
