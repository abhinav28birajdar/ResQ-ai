// Public API. All instants UTC ISO 8601, daily dates Gregorian in Asia/Kolkata.
export const districts = ["Pune", "Mumbai", "Nagpur"] as const;
export type FeedRegion = (typeof districts)[number];
export const centres: Record<FeedRegion, [number, number]> = {
  Pune: [73.8567, 18.5204],
  Mumbai: [72.8777, 19.076],
  Nagpur: [79.0882, 21.1458],
};
export type FeedLanguage = "en" | "hi" | "mr";
export type FeedHazard =
  | "flood"
  | "earthquake"
  | "landslide"
  | "cyclone"
  | "wildfire"
  | "heat"
  | "drought"
  | "storm";
export type Source = {
  name: string;
  url: string;
  status: "fresh" | "stale" | "unavailable";
  fetched_at: string | null;
  observed_at: string | null;
};
export type Weather = {
  time: string;
  temperature: number;
  feels_like: number | null;
  window?: "UTC";
  humidity: number;
  wind_kph: number;
  rain_mm: number;
  code: number;
  condition: string;
  is_day: boolean;
  hourly: Array<{
    rain_mm?: number;
    time: string;
    temperature: number;
    code: number;
    rain_chance: number | null;
    condition: string;
  }>;
  daily: Array<{
    date: string;
    low: number;
    high: number;
    code: number;
    condition: string;
    rain_chance: number | null;
    rain_mm: number;
  }>;
  source: Source;
};
export type FeedEvent = {
  id: string;
  hazard: FeedHazard | "weather";
  title: string;
  description: string;
  place: string;
  time: string;
  updated_at: string;
  lat: number;
  lng: number;
  distance_km: number;
  scope: "local" | "regional" | "global";
  severity: "info" | "green" | "orange" | "red";
  url: string;
  source: string;
  stale: boolean;
};
// GET /api/v1/live?region=Pune&language=en
export type LiveFeed = {
  region: FeedRegion;
  lat: number;
  lng: number;
  as_of: string;
  weather: Weather | null;
  events: FeedEvent[];
  sources: Source[];
};
// GET /api/v1/guidance?language=en [optional &q=flood]
export type Guide = {
  hazard: FeedHazard;
  title: string;
  text: string;
  publisher: string;
  url: string;
  jurisdiction: string;
  language: FeedLanguage;
  version: string;
  reviewed_at: string;
  valid_until: string;
};
export type Guidance = {
  guides: Guide[];
  reason: "unsupported" | "conflict" | "outdated" | null;
  fallback: string | null;
};
// GET /api/v1/contacts?region=Pune&language=en returns Contact[]
export type Contact = {
  name: string;
  number: string;
  url: string;
  publisher: string;
};
// GET /api/v1/facilities?region=Pune returns Facility[]
export type Facility = {
  id: string;
  name: string;
  location: string;
  kind: "hospital" | "shelter";
  lat: number | null;
  lng: number | null;
  capacity: number | null;
  url: string;
  publisher: string;
  reviewed_at: string;
};
