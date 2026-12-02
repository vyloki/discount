import type { BadgeVariant } from '@astryxdesign/core/Badge';

export interface PlatformMeta {
  id: string;
  label: string;
  badgeVariant: BadgeVariant;
  dotClass: string;
  description: string;
  buildSearchUrl: (query: string) => string;
}

export const PLATFORMS: PlatformMeta[] = [
  {
    id: 'bigbasket',
    label: 'BigBasket',
    badgeVariant: 'green',
    dotClass: 'bg-emerald-400',
    description: 'Scheduled and express grocery delivery via BBNow & BigBasket.',
    buildSearchUrl: (q) => `https://www.bigbasket.com/ps/?q=${encodeURIComponent(q)}`,
  },
  {
    id: 'amazon',
    label: 'Amazon',
    badgeVariant: 'blue',
    dotClass: 'bg-blue-400',
    description: 'Amazon Fresh & marketplace deals across India.',
    buildSearchUrl: (q) => `https://www.amazon.in/s?k=${encodeURIComponent(q)}`,
  },
  {
    id: 'flipkart_minutes',
    label: 'Flipkart Minutes',
    badgeVariant: 'cyan',
    dotClass: 'bg-sky-400',
    description: 'Ultra-fast 10-minute delivery offers from Flipkart Minutes.',
    buildSearchUrl: (q) => `https://www.flipkart.com/search?q=${encodeURIComponent(q)}`,
  },
  {
    id: 'zepto',
    label: 'Zepto',
    badgeVariant: 'purple',
    dotClass: 'bg-purple-400',
    description: '10-minute grocery & essentials quick commerce.',
    buildSearchUrl: (q) => `https://www.zeptonow.com/search?query=${encodeURIComponent(q)}`,
  },
  {
    id: 'blinkit',
    label: 'Blinkit',
    badgeVariant: 'yellow',
    dotClass: 'bg-amber-400',
    description: 'Instant grocery delivery catalog and markdowns.',
    buildSearchUrl: (q) => `https://blinkit.com/s/?q=${encodeURIComponent(q)}`,
  },
  {
    id: 'instamart',
    label: 'Instamart',
    badgeVariant: 'orange',
    dotClass: 'bg-orange-400',
    description: 'Swiggy Instamart local dark-store specials.',
    buildSearchUrl: (q) =>
      `https://www.swiggy.com/instamart/search?custom_back=true&query=${encodeURIComponent(q)}`,
  },
];

const PLATFORM_MAP = new Map<string, PlatformMeta>(PLATFORMS.map((p) => [p.id, p]));

export function normalizePlatformKey(platform: string): string {
  return platform.trim().toLowerCase().replace(/[\s-]+/g, '_');
}

export function getPlatformMeta(platform: string): PlatformMeta {
  const key = normalizePlatformKey(platform);
  return (
    PLATFORM_MAP.get(key) ?? {
      id: key,
      label: platform,
      badgeVariant: 'neutral',
      dotClass: 'bg-zinc-400',
      description: 'Commerce platform integration.',
      buildSearchUrl: (q) => `https://www.google.com/search?q=${encodeURIComponent(q)}`,
    }
  );
}

export function upgradeImageUrl(rawUrl?: string): string | undefined {
  if (!rawUrl) return undefined;

  // BigBasket: upgrade small/medium thumbnails (/p/s/, /p/m/) to large (/p/l/)
  if (rawUrl.includes('bbassets.com') || rawUrl.includes('bigbasket.com')) {
    return rawUrl.replace(/\/media\/uploads\/p\/(?:s|m)\//, '/media/uploads/p/l/');
  }

  // Amazon: upgrade compact _AC_UL320_ / _SX300_ / _SY300_ thumbnails to 800px
  if (rawUrl.includes('media-amazon.com') || rawUrl.includes('images-amazon.com')) {
    return rawUrl.replace(/\._(?:AC_)?[A-Z]{2,3}\d+[^.]*\./, '._AC_SL800_.');
  }

  // Flipkart / Flipkart Minutes: upgrade 280/400px resize & quality
  if (rawUrl.includes('flixcart.com')) {
    return rawUrl
      .replace(/\/image\/\d+\/\d+\//, '/image/800/800/')
      .replace(/([?&])q=\d+/, '$1q=90');
  }

  // Swiggy Instamart: upgrade w_400 to w_800
  if (rawUrl.includes('swiggy.com')) {
    return rawUrl.replace(/([,/])w_\d+/, '$1w_800');
  }

  return rawUrl;
}

export function shouldCoverImage(rawUrl?: string): boolean {
  if (!rawUrl) return false;
  // Flipkart Minutes product cards use full-bleed warm studio backdrops
  return rawUrl.includes('flixcart.com');
}

export function resolveProductUrl(
  rawUrl: string | undefined,
  platform: string,
  productName: string
): string {
  if (rawUrl && rawUrl.startsWith('http')) {
    return rawUrl;
  }
  return getPlatformMeta(platform).buildSearchUrl(productName);
}

export const PLATFORM_SELECTOR_OPTIONS = [
  { value: 'all', label: 'All Platforms' },
  ...PLATFORMS.map((p) => ({ value: p.id, label: p.label })),
];
