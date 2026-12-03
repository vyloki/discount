export interface Deal {
  id: number;
  name: string;
  platform: string;
  mrp: number;
  price: number;
  discount_pct: number;
  url: string;
  image_url?: string;
  category_id?: number;
  scraped_at?: string;
  created_at?: string;
  is_active?: boolean;
  is_favorite?: boolean;
}

export interface User {
  id: number;
  email: string;
  name: string;
  created_at: string;
  telegram_chat_id?: string;
}

export interface Category {
  id: number;
  platform: string;
  name: string;
  category_id: string;
}

export interface Platform {
  name: string;
  display_name: string;
  enabled: boolean;
  categories: Category[];
}

export interface UserSettings {
  discount_threshold: number;
  theme: 'light' | 'dark';
  location_pincode?: string;
  location_lat?: number;
  location_lng?: number;
  notifications_enabled: boolean;
  telegram_chat_id?: string;
}

export interface PlatformSettings {
  platform: string;
  enabled: boolean;
  categories_enabled: string[];
}

export interface ScanHistory {
  id: number;
  platform: string;
  scan_type: string;
  deals_found: number;
  started_at: string;
  completed_at?: string;
  status: 'running' | 'completed' | 'failed';
}

export interface ErrorLog {
  id: number;
  platform: string;
  error_type: string;
  error_message: string;
  solution?: string;
  resolved: boolean;
  occurred_at: string;
}

export interface PaginatedResponse<T> {
  data: T[];
  total: number;
  total_pages: number;
}

export interface PlatformSessionInfo {
  platform: string;
  display_name: string;
  has_cookie: boolean;
  cookie_length: number;
  cookie_preview: string;
  status: string;
  source: string;
  optional_cookie: boolean;
  domains: string[];
  extra_keys: string[];
  updated_at?: string | null;
  last_validated_at?: string | null;
  last_error?: string | null;
}

export interface SyncTokenInfo {
  sync_token: string;
  sync_endpoint: string;
}

export interface SessionValidateResult {
  platform: string;
  display_name: string;
  valid: boolean;
  status: string;
  message: string;
}