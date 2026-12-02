import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatCurrency(amount: number): string {
  const isWhole = Math.abs(amount - Math.round(amount)) < 0.005;
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: isWhole ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function formatDiscount(pct: number): string {
  return `${Math.round(pct)}% OFF`;
}

const TRAILING_QTY_RE =
  /\s*\(([^)]*\d\s*(?:g|gm|gms|kg|ml|l|ltr|litre|litres|pc|pcs|piece|pieces|unit|units|pack|bags|tablets|caps|sachets)\b[^)]*)\)\s*$/i;

export function cleanProductTitle(rawName: string): { title: string; quantity?: string } {
  let text = rawName.trim().replace(/(?<!\s)\(/g, ' (');

  if (text.includes('|')) {
    const parts = text
      .split('|')
      .map((part) => part.trim())
      .filter(Boolean);
    if (parts.length > 0) {
      text =
        parts[0].length >= 6 || parts.length === 1
          ? parts[0]
          : `${parts[0]} ${parts[1]}`;
    }
  }

  let quantity: string | undefined;
  const qtyMatch = text.match(TRAILING_QTY_RE);
  if (qtyMatch) {
    quantity = qtyMatch[1].trim();
    text = text.slice(0, qtyMatch.index).trim();
  }

  return { title: text || rawName, quantity };
}

export function formatDate(date: string | Date): string {
  return new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(date));
}

export function truncate(str: string, length: number): string {
  if (str.length <= length) return str;
  return str.slice(0, length) + '...';
}
