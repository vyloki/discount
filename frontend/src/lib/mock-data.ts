import { Deal, User, UserSettings, ScanHistory, PlatformSettings, ErrorLog } from '@/types';

const mockUser: User = {
  id: 1,
  email: 'demo@discounthunter.com',
  name: 'Demo User',
  created_at: new Date().toISOString(),
};

const mockDeals: Deal[] = [
  {
    id: 1,
    name: 'Amul Butter 500g',
    platform: 'BigBasket',
    mrp: 85,
    price: 45,
    discount_pct: 47,
    url: 'https://bigbasket.com',
    image_url: 'https://placehold.co/200x200/orange/white?text=Amul',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 2,
    name: 'Almonds 1kg',
    platform: 'Zepto',
    mrp: 1200,
    price: 549,
    discount_pct: 54,
    url: 'https://zepto.com',
    image_url: 'https://placehold.co/200x200/brown/white?text=Almonds',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 3,
    name: 'Chicken Breast 1kg',
    platform: 'Blinkit',
    mrp: 400,
    price: 199,
    discount_pct: 50,
    url: 'https://blinkit.com',
    image_url: 'https://placehold.co/200x200/pink/white?text=Chicken',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 4,
    name: 'Rice Basmati 5kg',
    platform: 'Instamart',
    mrp: 800,
    price: 320,
    discount_pct: 60,
    url: 'https://instamart.com',
    image_url: 'https://placehold.co/200x200/white/black?text=Rice',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 5,
    name: 'Olive Oil 1L',
    platform: 'BigBasket',
    mrp: 1500,
    price: 525,
    discount_pct: 65,
    url: 'https://bigbasket.com',
    image_url: 'https://placehold.co/200x200/green/white?text=Olive+Oil',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 6,
    name: 'Milk 1L',
    platform: 'Zepto',
    mrp: 60,
    price: 25,
    discount_pct: 58,
    url: 'https://zepto.com',
    image_url: 'https://placehold.co/200x200/white/blue?text=Milk',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 7,
    name: 'Eggs (12 pcs)',
    platform: 'Blinkit',
    mrp: 120,
    price: 55,
    discount_pct: 54,
    url: 'https://blinkit.com',
    image_url: 'https://placehold.co/200x200/yellow/black?text=Eggs',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 8,
    name: 'Sugar 1kg',
    platform: 'Instamart',
    mrp: 50,
    price: 22,
    discount_pct: 56,
    url: 'https://instamart.com',
    image_url: 'https://placehold.co/200x200/white/black?text=Sugar',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 9,
    name: 'Sunflower Oil 1L',
    platform: 'BigBasket',
    mrp: 200,
    price: 89,
    discount_pct: 55,
    url: 'https://bigbasket.com',
    image_url: 'https://placehold.co/200x200/yellow/black?text=Oil',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 10,
    name: 'Bread Whole Wheat',
    platform: 'Zepto',
    mrp: 80,
    price: 35,
    discount_pct: 56,
    url: 'https://zepto.com',
    image_url: 'https://placehold.co/200x200/brown/white?text=Bread',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 11,
    name: 'Yogurt 500g',
    platform: 'Blinkit',
    mrp: 70,
    price: 28,
    discount_pct: 60,
    url: 'https://blinkit.com',
    image_url: 'https://placehold.co/200x200/white/pink?text=Yogurt',
    scraped_at: new Date().toISOString(),
  },
  {
    id: 12,
    name: 'Toor Dal 1kg',
    platform: 'Instamart',
    mrp: 180,
    price: 72,
    discount_pct: 60,
    url: 'https://instamart.com',
    image_url: 'https://placehold.co/200x200/yellow/black?text=Dal',
    scraped_at: new Date().toISOString(),
  },
];

const mockSettings: UserSettings = {
  discount_threshold: 50,
  theme: 'dark',
  notifications_enabled: true,
  telegram_chat_id: '123456789',
  location_pincode: '500084',
  location_lat: 17.4699,
  location_lng: 78.3578,
};

const mockHistory: ScanHistory[] = [
  { id: 1, platform: 'BigBasket', scan_type: 'full', deals_found: 45, started_at: new Date(Date.now() - 30 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 25 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 2, platform: 'Zepto', scan_type: 'full', deals_found: 32, started_at: new Date(Date.now() - 35 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 30 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 3, platform: 'Blinkit', scan_type: 'full', deals_found: 28, started_at: new Date(Date.now() - 40 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 35 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 4, platform: 'Instamart', scan_type: 'full', deals_found: 51, started_at: new Date(Date.now() - 45 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 40 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 5, platform: 'BigBasket', scan_type: 'full', deals_found: 42, started_at: new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 2 * 60 * 60 * 1000 + 5 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 6, platform: 'Zepto', scan_type: 'full', deals_found: 38, started_at: new Date(Date.now() - 2.5 * 60 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 2.5 * 60 * 60 * 1000 + 4 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 7, platform: 'Blinkit', scan_type: 'incremental', deals_found: 12, started_at: new Date(Date.now() - 3 * 60 * 60 * 1000).toISOString(), completed_at: new Date(Date.now() - 3 * 60 * 60 * 1000 + 2 * 60 * 1000).toISOString(), status: 'completed' },
  { id: 8, platform: 'Zepto', scan_type: 'full', deals_found: 0, started_at: new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString(), status: 'failed' },
];

const mockErrors: ErrorLog[] = [
  { id: 1, platform: 'Zepto', error_type: 'NetworkError', error_message: 'Failed to fetch: timeout', solution: 'Retry the scan', resolved: false, occurred_at: new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString() },
  { id: 2, platform: 'BigBasket', error_type: 'ParseError', error_message: 'Failed to parse response', solution: 'Update the parser', resolved: true, occurred_at: new Date(Date.now() - 48 * 60 * 60 * 1000).toISOString() },
  { id: 3, platform: 'Blinkit', error_type: 'AuthError', error_message: 'Session expired', solution: 'Refresh the cookie', resolved: false, occurred_at: new Date(Date.now() - 12 * 60 * 60 * 1000).toISOString() },
];

const mockPlatforms: PlatformSettings[] = [
  { platform: 'BigBasket', enabled: true, categories_enabled: ['vegetables', 'fruits', 'dairy'] },
  { platform: 'Zepto', enabled: true, categories_enabled: ['snacks', 'beverages'] },
  { platform: 'Blinkit', enabled: true, categories_enabled: ['meat', 'dairy'] },
  { platform: 'Instamart', enabled: false, categories_enabled: [] },
];

export const mockApi = {
  login: async (email: string, password: string) => {
    await new Promise(resolve => setTimeout(resolve, 500));
    if (email && password) {
      const token = btoa(JSON.stringify({ email, exp: Date.now() + 86400000 }));
      localStorage.setItem('token', token);
      localStorage.setItem('user', JSON.stringify(mockUser));
      return { access_token: token, user: mockUser };
    }
    throw new Error('Invalid credentials');
  },
  register: async (data: { email: string; password: string; name: string }) => {
    await new Promise(resolve => setTimeout(resolve, 500));
    const token = btoa(JSON.stringify({ email: data.email, exp: Date.now() + 86400000 }));
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify({ ...mockUser, email: data.email, name: data.name }));
    return { access_token: token, user: { ...mockUser, email: data.email, name: data.name } };
  },
  getCurrentUser: async () => {
    const userStr = localStorage.getItem('user');
    if (userStr) return JSON.parse(userStr);
    return mockUser;
  },
  getDeals: async (params?: {
    platform?: string;
    min_discount?: number;
    search?: string;
    sort?: string;
    page?: number;
    limit?: number;
  }) => {
    await new Promise(resolve => setTimeout(resolve, 300));
    let deals = [...mockDeals];
    if (params?.platform) deals = deals.filter((d: Deal) => d.platform === params.platform);
    if (params?.min_discount) deals = deals.filter((d: Deal) => d.discount_pct >= (params.min_discount ?? 0));
    if (params?.search) {
      const search = params.search.toLowerCase();
      deals = deals.filter((d: Deal) => d.name.toLowerCase().includes(search));
    }
    if (params?.sort === 'price_asc') deals.sort((a: Deal, b: Deal) => a.price - b.price);
    else deals.sort((a: Deal, b: Deal) => b.discount_pct - a.discount_pct);
    const page = params?.page || 1;
    const limit = params?.limit || 12;
    const start = (page - 1) * limit;
    return { data: deals.slice(start, start + limit), total: deals.length, page, limit, total_pages: Math.ceil(deals.length / limit) };
  },
  getDeal: async (id: number) => {
    await new Promise(resolve => setTimeout(resolve, 200));
    const deal = mockDeals.find((d: Deal) => d.id === id);
    if (!deal) throw new Error('Deal not found');
    return deal;
  },
  triggerScan: async (platform?: string) => {
    await new Promise(resolve => setTimeout(resolve, 1000));
    return { success: true, platform };
  },
  getUserSettings: async () => {
    await new Promise(resolve => setTimeout(resolve, 200));
    return mockSettings;
  },
  updateUserSettings: async (data: Partial<UserSettings>) => {
    await new Promise(resolve => setTimeout(resolve, 300));
    return { ...mockSettings, ...data };
  },
  getScanHistory: async () => {
    await new Promise(resolve => setTimeout(resolve, 200));
    return mockHistory;
  },
  getErrorLogs: async () => {
    await new Promise(resolve => setTimeout(resolve, 200));
    return mockErrors;
  },
  getPlatformSettings: async () => {
    await new Promise(resolve => setTimeout(resolve, 200));
    return mockPlatforms;
  },
  updatePlatformSettings: async (data: PlatformSettings[]) => {
    await new Promise(resolve => setTimeout(resolve, 300));
    return data;
  },
};

export { mockUser, mockDeals, mockSettings, mockHistory, mockErrors, mockPlatforms };