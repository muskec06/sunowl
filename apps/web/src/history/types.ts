export interface SeriesResponse {
  device_id: number;
  point: string;
  unit: string | null;
  bucket: string;
  points: [string, number | null][];
}

export interface Series extends SeriesResponse {
  name: string;
}
