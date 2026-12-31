export interface TsPoint { bucket: string; detections: number; high_confidence: number; frp_sum_mw: number; frp_missing_count: number; partial: boolean }
export interface TimeSeries { bucket: "day" | "week" | "month"; tz: string; points: TsPoint[]; missing_buckets: string[] }
export interface Breakdown {
  by_confidence: { confidence: string; detections: number; frp_sum_mw: number }[];
  by_satellite: { satellite: string; detections: number; high_confidence: number; frp_sum_mw: number; frp_mean_mw: number | null; frp_max_mw: number | null }[];
  stats: {
    detections: number; detections_with_frp: number; days_with_data: number; first_acquisition_utc: string | null; last_acquisition_utc: string | null;
    peak_day: { day: string; detections: number } | null; frp_mean_mw: number | null; frp_max_mw: number | null; frp_median_mw: number | null; frp_p95_mw: number | null;
  };
}
export interface GridCell { rank: number; lat_min: number; lat_max: number; lon_min: number; lon_max: number; center_lat: number; center_lon: number; detections: number; high_confidence: number; frp_sum_mw: number }
export interface ProvinceRank { rank: number; province: string; detections: number; high_confidence: number; frp_sum_mw: number; share_of_detections: number }
export interface ProvinceResp {
  rank_by: string; boundary_status: string; boundary_version: string | null;
  coverage: { provinces: number; attributed: number; unmatched: number; pending: number; total: number };
  provinces: ProvinceRank[]; note: string;
}
export interface GridResp { cell_degrees: number; rank_by: string; total_cells: number; cells: GridCell[] }
