export type HomeStatus = 'pending' | 'active' | 'sold' | 'removed' | 'error';

export interface Home {
  id: number;
  url: string;
  slug: string;
  address: string;
  postal_code: string;
  city: string;
  property_type: string | null;
  price: number | null;
  original_price: number | null;
  price_drop_pct: number | null;
  housing_area: number | null;
  weighted_area: number | null;
  lot_area: number | null;
  rooms: number | null;
  toilets: number | null;
  year_built: number | null;
  energy_label: string | null;
  monthly_expense: number | null;
  down_payment: number | null;
  public_valuation: number | null;
  days_on_market: number | null;
  realtor: string | null;
  open_house: string | null;
  nearest_school: string | null;
  nearest_school_m: number | null;
  lat: number | null;
  lon: number | null;
  price_per_m2: number | null;
  price_to_valuation: number | null;
  nearest_stog: string | null;
  nearest_stog_km: number | null;
  nearest_letbane: string | null;
  nearest_letbane_km: number | null;
  ai_summary: string;
  ai_highlights: string[];
  ai_concerns: string[];
  ai_questions_for_viewing: string[];
  status: HomeStatus;
  status_message: string | null;
  rating_a: number | null;
  rating_b: number | null;
  note: string | null;
  created_at: string;
  updated_at: string;
  scraped_at: string | null;
}

export interface Observation {
  home_id: number | null;
  title: string;
  body: string;
}

export interface Comparison {
  id: number | null;
  created_at: string | null;
  home_ids: number[];
  headline: string;
  observations: Observation[];
}

export interface Station {
  name: string;
  type: 'stog' | 'letbane';
  lat: number;
  lon: number;
}
