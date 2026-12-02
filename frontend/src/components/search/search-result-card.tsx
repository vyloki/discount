'use client';

import { Badge } from '@astryxdesign/core/Badge';
import { Icon } from '@astryxdesign/core/Icon';
import { SparklesIcon } from '@heroicons/react/24/outline';
import { ProductOfferCard } from '@/components/deals/product-deal-card';

export interface SearchResult {
  name: string;
  platform: string;
  mrp: number;
  price: number;
  discount_pct: number;
  url?: string;
  image_url?: string;
  is_cheapest?: boolean;
}

interface SearchResultCardProps {
  result: SearchResult;
}

export function SearchResultCard({ result }: SearchResultCardProps) {
  const isCheapest = Boolean(result.is_cheapest);

  return (
    <ProductOfferCard
      name={result.name}
      platform={result.platform}
      mrp={result.mrp}
      price={result.price}
      discountPct={result.discount_pct}
      url={result.url}
      imageUrl={result.image_url}
      isHighlighted={isCheapest}
      actionLabel={isCheapest ? 'Buy Cheapest' : 'View Deal'}
      topBanner={
        isCheapest ? (
          <Badge
            variant="success"
            icon={<Icon icon={SparklesIcon} size="sm" />}
            label="Cheapest Option"
          />
        ) : undefined
      }
    />
  );
}
