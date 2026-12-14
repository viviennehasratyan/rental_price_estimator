// Typed client for the RentScope backend. All data shown in the UI comes from here.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "The RentScope server could not be reached. Check your connection and try again.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    if (body?.detail) {
      msg = Array.isArray(body.detail)
        ? body.detail.map((d: { msg: string }) => d.msg.replace(/^Value error, /, "")).join(". ")
        : String(body.detail);
    }
    throw new ApiError(res.status, msg);
  }
  return body as T;
}


export interface RentLimits {
  rent_min_amd: number;
  rent_max_amd: number;
  rent_typical_min_amd: number;
  rent_typical_max_amd: number;
}

export interface Summary {
  listings: number;
  median_rent_amd?: number;
  mean_rent_amd?: number;
  median_rent_per_sqm_amd?: number;
  median_area_sqm?: number;
  p25_rent_amd?: number;
  p75_rent_amd?: number;
}

export interface DistrictRow extends Summary {
  district: string;
  sufficient: boolean;
}

export interface Bin {
  from: number;
  to: number;
  count: number;
}

export interface RoomRow extends Summary {
  rooms: string;
}

/** The one rate snapshot the whole UI converts with. */
export interface ExchangeRate {
  amd_per_usd: number;
  source: string;
  status: "live" | "cached" | "dataset";
  effective_date: string | null;
  fetched_at: string | null;
  age_seconds: number | null;
  is_fresh: boolean;
  detail: string | null;
}

export interface BuildingTypeOption {
  value: string;
  training_rows: number | null;
  well_evidenced: boolean;
}

export interface Limits {
  rent_min_amd: number;
  rent_max_amd: number;
  rent_typical_min_amd: number;
  rent_typical_max_amd: number;
}

export interface ModelCard {
  model_version: string;
  trained_at: string;
  algorithm: string;
  features: string[];
  data: { rows_used: number; usable_rows: number; rows_excluded_as_extreme: number; train_rows: number; test_rows: number; sources: Record<string, number> };
  validation: {
    method: string;
    cross_validation: { model: string; mae_amd: number; rmse_amd: number; r2: number; median_abs_pct_error: number }[];
    test: { mae_amd: number; rmse_amd: number; r2: number; median_abs_pct_error: number };
    median_baseline_test: { mae_amd: number; rmse_amd: number; r2: number };
  };
  interval: { level: number; method: string; test_coverage: number };
  feature_importance: { feature: string; importance: number }[];
  input_ranges: Record<string, { min: number; p01: number; p99: number; max: number }>;
  district_counts: Record<string, number>;
  min_district_records: number;
  feature_set?: string;
  uses_building_features?: boolean;
  building_type_options?: BuildingTypeOption[];
  building_feature_coverage?: Record<string, { rows_known: number; rows_total: number; coverage_pct: number; categories: Record<string, number> }>;
}

export interface Meta {
  districts: { name: string; listings: number }[];
  min_district_records: number;
  exchange_rate: ExchangeRate | null;
  /** Superseded by exchange_rate; kept so older callers keep working. */
  usd_rate_amd: number | null;
  building_types: BuildingTypeOption[];
  renovation_conditions: string[];
  model_uses_building_features: boolean;
  limits: Limits;
  model: ModelCard | null;
  model_error: string | null;
  loaded_at: string;
}

export interface Overview extends Summary {
  raw_rent_records: number;
  districts_covered: number;
  sources: Record<string, number>;
  exchange_rate: ExchangeRate | null;
  usd_rate_amd: number | null;
}

export interface DistrictsResponse {
  total_listings: number;
  city_median_rent_per_sqm_amd: number | null;
  min_district_records: number;
  usd_rate_amd: number | null;
  exchange_rate: ExchangeRate;
  districts: DistrictRow[];
}

export interface DistrictDetail extends Summary {
  district: string;
  sufficient: boolean;
  rent_histogram: Bin[];
  rent_per_sqm_histogram: Bin[];
  rooms: RoomRow[];
}

export interface Distribution {
  listings: number;
  rent_histogram: Bin[];
  rent_per_sqm_histogram: Bin[];
  rooms: RoomRow[];
}

export interface Comparable {
  district: string;
  area_sqm: number;
  rooms: number | null;
  floor: number | null;
  total_floors: number | null;
  rent_amd: number;
  rent_original: number | null;
  currency_original: string | null;
  rent_per_sqm_amd: number;
  building_type: string | null;
  construction_type: string | null;
  is_new_build: boolean | null;
  renovation_condition: string | null;
  source: string;
  published_at: string | null;
  listing_url: string | null;
}

export interface EstimateInput {
  district: string;
  area_sqm: number;
  rooms: number | null;
  floor: number | null;
  total_floors: number | null;
  building_type: string | null;
  renovation_condition: string | null;
  advertised_price: number | null;
  currency: "AMD" | "USD";
}

export interface EstimateResult {
  model_version: string;
  predicted_at: string;
  input: EstimateInput;
  estimate: { estimate_amd: number; low_amd: number; high_amd: number; interval_level: number; rent_per_sqm_amd: number; building_type: string | null } | null;
  comparison: { advertised_amd: number; difference_amd: number; difference_pct: number; assessment: "below" | "within" | "above"; advertised_per_sqm_amd: number } | null;
  refusal: string | null;
  warnings: string[];
  comparables: Comparable[];
  comparables_considered: number;
  district_stats: Summary;
  exchange_rate: ExchangeRate | null;
  usd_rate_amd: number | null;
  limits: RentLimits;
  model_uses_building_features: boolean;
}

export interface AnomalyRow {
  listing_id: number;
  source: string;
  district: string;
  rooms: number | null;
  area_sqm: number;
  asking_rent_amd: number;
  market_rent_amd: number | null;
  deviation_pct: number | null;
  category: string;
  reason: string;
  method: string;
  review_status: string;
  listing_url: string | null;
}

export interface AnomaliesResponse {
  total_listings: number;
  counts: Record<string, number>;
  total_matching: number;
  records: AnomalyRow[];
}

export interface AnalyzeResult {
  building_type_used?: string;
  assessment: "unusually_high" | "unusually_low" | "typical" | "insufficient_data";
  group_size: number;
  message?: string;
  asking_rent_amd?: number;
  market_rent_amd?: number;
  median_rent_per_sqm_amd?: number;
  deviation_pct?: number;
  typical_low_per_sqm_amd?: number;
  typical_high_per_sqm_amd?: number;
  method?: string;
  warnings?: string[];
  usd_rate_amd?: number | null;
  exchange_rate?: ExchangeRate | null;
}

export interface Trends {
  available: boolean;
  reason?: string;
  points?: { month: string; listings: number; median_rent_per_sqm_amd: number }[];
}

const qs = (params: Record<string, string | number | null | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  meta: () => request<Meta>("/meta"),
  exchangeRate: () => request<ExchangeRate>("/exchange-rate"),
  overview: () => request<Overview>("/market/overview"),
  districts: (f: { rooms?: string; min_area?: number | null; max_area?: number | null } = {}) =>
    request<DistrictsResponse>(`/market/districts${qs(f)}`),
  district: (name: string, f: { rooms?: string; min_area?: number | null; max_area?: number | null } = {}) =>
    request<DistrictDetail>(`/market/districts/${encodeURIComponent(name)}${qs(f)}`),
  distribution: (district?: string) => request<Distribution>(`/market/distribution${qs({ district })}`),
  trends: () => request<Trends>("/market/trends"),
  estimate: (body: EstimateInput) => request<EstimateResult>("/estimate", { method: "POST", body: JSON.stringify(body) }),
  anomalies: (f: { category?: string; district?: string; limit?: number }) =>
    request<AnomaliesResponse>(`/listings/anomalies${qs(f)}`),
  analyze: (body: { district: string; area_sqm: number; rooms: number; asking_price: number; currency: "AMD" | "USD"; building_type?: string | null }) =>
    request<AnalyzeResult>("/listings/analyze", { method: "POST", body: JSON.stringify(body) }),
};
