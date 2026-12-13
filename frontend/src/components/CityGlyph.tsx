import { useEffect, useMemo, useState } from "react";
import type { FeatureCollection, Geometry, Position } from "geojson";
import { loadDistrictShapes } from "./YerevanMap";
import type { DistrictRow } from "../lib/api";
import { breaks, colorFor } from "../lib/colors";

// Static SVG rendering of the real district boundaries, coloured by live data.
export default function CityGlyph({ rows, className = "" }: { rows: DistrictRow[]; className?: string }) {
  const [geo, setGeo] = useState<FeatureCollection<Geometry, { name_en: string; name_hy: string }> | null>(null);
  useEffect(() => {
    loadDistrictShapes().then(setGeo).catch(() => setGeo(null));
  }, []);

  const b = useMemo(
    () => breaks(rows.filter((r) => r.sufficient && r.median_rent_per_sqm_amd).map((r) => r.median_rent_per_sqm_amd!)),
    [rows],
  );
  const byName = useMemo(() => Object.fromEntries(rows.map((r) => [r.district, r])), [rows]);

  const paths = useMemo(() => {
    if (!geo) return [];
    const all: Position[] = [];
    const rings = (g: Geometry): Position[][] =>
      g.type === "Polygon" ? g.coordinates : g.type === "MultiPolygon" ? g.coordinates.flat() : [];
    geo.features.forEach((f) => rings(f.geometry).forEach((r) => all.push(...r)));
    const xs = all.map((p) => p[0]);
    const ys = all.map((p) => p[1]);
    const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const kx = Math.cos(((minY + maxY) / 2) * (Math.PI / 180));
    const w = (maxX - minX) * kx;
    const h = maxY - minY;
    const s = 500 / Math.max(w, h);
    const proj = (p: Position) => [((p[0] - minX) * kx * s).toFixed(1), ((maxY - p[1]) * s).toFixed(1)];
    return geo.features.map((f) => ({
      name: f.properties.name_en,
      d: rings(f.geometry).map((r) => "M" + r.map((p) => proj(p).join(",")).join("L") + "Z").join(""),
      vw: w * s,
      vh: h * s,
    }));
  }, [geo]);

  if (!paths.length) return <div className={className} />;
  return (
    <svg
      viewBox={`-4 -4 ${paths[0].vw + 8} ${paths[0].vh + 8}`}
      className={className}
      role="img"
      aria-label="Yerevan districts coloured by median rent per square metre"
    >
      {paths.map((p) => {
        const row = byName[p.name];
        return (
          <path
            key={p.name}
            d={p.d}
            fill={colorFor(row?.sufficient ? row.median_rent_per_sqm_amd : null, b)}
            stroke="#F7F4F1"
            strokeWidth={1.6}
          >
            <title>{p.name}</title>
          </path>
        );
      })}
    </svg>
  );
}
