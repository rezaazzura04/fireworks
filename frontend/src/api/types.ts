export interface Summary {
  filters: Record<string, string | null>;
  detections: number;
  detections_in_indonesia: number | null;
  high_confidence: number;
  frp_sum_mw: number;
  frp_missing_count: number;
  oldest_acquisition_utc: string | null;
  newest_acquisition_utc: string | null;
  provinces_attributed: number | null;
  provinces_unavailable_reason: string | null;
  province_coverage?: { attributed: number; unmatched: number; pending: number };
}
export interface PointProps { time_utc: string; frp: number | null; confidence: string | null; satellite: string; instrument: string | null; source: string; province?: string | null }
export interface PointFeature { type: "Feature"; geometry: { type: "Point"; coordinates: [number, number] }; properties: PointProps }
export interface PointCollection {
  type: "FeatureCollection";
  features: PointFeature[];
  meta: { total: number; returned: number; truncated: boolean; limit: number };
}
