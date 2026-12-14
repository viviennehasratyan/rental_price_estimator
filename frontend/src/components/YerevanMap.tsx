import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import { useMoney } from "../lib/currency";
import type { DistrictRow } from "../lib/api";
import { breaks, colorFor, INSUFFICIENT, SCALE } from "../lib/colors";

type Props = {
  rows: DistrictRow[];
  selected: string[];
  onSelect: (district: string) => void;
  height?: string;
};

type Props2 = { name_en: string; name_hy: string };

let geoCache: Promise<FeatureCollection<Geometry, Props2>> | null = null;
export function loadDistrictShapes() {
  geoCache ??= fetch("/data/yerevan-districts.geojson").then((r) => {
    if (!r.ok) throw new Error("District boundaries could not be loaded");
    return r.json();
  });
  return geoCache;
}

/** Area-weighted centroid of the largest ring, so labels sit inside the shape. */
function labelPoint(g: Geometry): L.LatLng | null {
  const rings = g.type === "Polygon" ? [g.coordinates[0]] : g.type === "MultiPolygon" ? g.coordinates.map((p) => p[0]) : [];
  let best: { a: number; x: number; y: number } | null = null;
  for (const r of rings) {
    let a = 0, cx = 0, cy = 0;
    for (let i = 0; i < r.length - 1; i++) {
      const [x0, y0] = r[i];
      const [x1, y1] = r[i + 1];
      const k = x0 * y1 - x1 * y0;
      a += k;
      cx += (x0 + x1) * k;
      cy += (y0 + y1) * k;
    }
    if (a === 0) continue;
    const c = { a: Math.abs(a), x: cx / (3 * a), y: cy / (3 * a) };
    if (!best || c.a > best.a) best = c;
  }
  return best ? L.latLng(best.y, best.x) : null;
}

export default function YerevanMap({ rows, selected, onSelect, height = "560px" }: Props) {
  const { perSqm } = useMoney();
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layer = useRef<L.GeoJSON | null>(null);
  const labelLayer = useRef<L.LayerGroup | null>(null);
  const fitted = useRef(false);
  const [geo, setGeo] = useState<FeatureCollection<Geometry, Props2> | null>(null);
  const [geoError, setGeoError] = useState<string | null>(null);

  const byName = useMemo(() => Object.fromEntries(rows.map((r) => [r.district, r])), [rows]);
  const b = useMemo(
    () => breaks(rows.filter((r) => r.sufficient && r.median_rent_per_sqm_amd).map((r) => r.median_rent_per_sqm_amd!)),
    [rows],
  );

  useEffect(() => {
    loadDistrictShapes().then(setGeo).catch((e) => setGeoError(e.message));
  }, []);

  useEffect(() => {
    if (!el.current || map.current) return;
    const m = L.map(el.current, { zoomControl: true, scrollWheelZoom: false, minZoom: 10, maxZoom: 16, zoomSnap: 0.25 });
    // No third-party basemap: the official district shapes are the map, so it
    // renders even without outside services during a presentation.
    m.attributionControl.addAttribution("District boundaries: Yerevan Municipality GIS");
    m.setView([40.18, 44.52], 11);
    map.current = m;
    const ro = new ResizeObserver(() => m.invalidateSize());
    ro.observe(el.current);
    return () => {
      ro.disconnect();
      m.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    if (!m || !geo) return;
    layer.current?.remove();
    labelLayer.current?.remove();
    const labels = L.layerGroup();
    const gj = L.geoJSON(geo, {
      style: (f?: Feature<Geometry, Props2>) => {
        const row = f ? byName[f.properties.name_en] : undefined;
        const isSel = f ? selected.includes(f.properties.name_en) : false;
        const value = row?.sufficient ? row.median_rent_per_sqm_amd : null;
        return {
          fillColor: colorFor(value, b),
          fillOpacity: value == null ? 0.7 : 0.92,
          color: isSel ? "#181A2F" : "#F7F4F1",
          weight: isSel ? 3 : 1.2,
          dashArray: value == null ? "4 3" : undefined,
        };
      },
      onEachFeature: (f: Feature<Geometry, Props2>, lyr) => {
        const name = f.properties.name_en;
        const row = byName[name];
        const line = !row || row.listings === 0
          ? "No listings in the current selection"
          : row.sufficient
            ? `${perSqm(row.median_rent_per_sqm_amd)} median · ${row.listings} listings`
            : `Insufficient data (${row.listings} listings)`;
        const center = labelPoint(f.geometry) ?? (lyr as L.Polygon).getBounds().getCenter();
        L.tooltip({ permanent: true, direction: "center", className: "district-label" })
          .setLatLng(center)
          .setContent(name.replace("-", "-<br/>"))
          .addTo(labels);
        lyr.bindTooltip(`<strong>${name}</strong> · ${f.properties.name_hy}<br/>${line}`, {
          className: "district-tip",
          sticky: true,
        });
        lyr.on({
          click: () => onSelect(name),
          mouseover: (e) => (e.target as L.Path).setStyle({ weight: 3, color: "#181A2F" }),
          mouseout: (e) => gj.resetStyle(e.target as L.Path),
          keypress: () => onSelect(name),
        });
      },
    }).addTo(m);
    labels.addTo(m);
    layer.current = gj;
    labelLayer.current = labels;
    if (!fitted.current) {
      fitted.current = true;
      const fit = () => {
        m.invalidateSize();
        m.fitBounds(gj.getBounds(), { padding: [10, 10] });
      };
      fit();
      setTimeout(fit, 150);
    }
  }, [geo, byName, b, selected, onSelect]);

  return (
    <div className="relative">
      <div ref={el} style={{ height }} className="w-full" role="application" aria-label="Map of Yerevan districts" />
      {geoError && (
        <div className="absolute inset-x-4 top-4 z-[500] bg-white p-3 text-sm text-crimson">{geoError}</div>
      )}
      <Legend breaks={b} />
    </div>
  );
}

function Legend({ breaks: b }: { breaks: number[] }) {
  if (b.length === 0) return null;
  const k = (v: number) => `${Math.round(v / 100) / 10}K`;
  return (
    <div className="absolute bottom-3 left-3 z-[500] bg-white/95 px-3 py-2.5 text-[11px] shadow-sm">
      <p className="mb-1.5 font-semibold text-navy">Median rent per m² (AMD / month)</p>
      <div className="flex">
        {SCALE.map((c) => (
          <span key={c} className="h-2.5 w-9" style={{ background: c }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-muted num">
        <span>&lt; {k(b[0])}</span>
        <span>&gt; {k(b[b.length - 1])}</span>
      </div>
      <div className="mt-1.5 flex items-center gap-1.5 text-muted">
        <span className="inline-block h-2.5 w-4 border border-dashed border-slate" style={{ background: INSUFFICIENT }} />
        Insufficient data
      </div>
    </div>
  );
}
