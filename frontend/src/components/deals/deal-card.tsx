'use client';

import { useToast } from '@astryxdesign/core/Toast';
import { Deal } from '@/types';
import { useToggleFavorite } from '@/hooks/use-deals';
import { ProductOfferCard } from './product-deal-card';

interface DealCardProps {
  deal: Deal;
}

export function DealCard({ deal }: DealCardProps) {
  const toggleFavorite = useToggleFavorite();
  const showToast = useToast();

  const handleToggleFavorite = async () => {
    try {
      await toggleFavorite.mutateAsync(deal.id);
      showToast({
        body: deal.is_favorite ? 'Removed from favorites' : 'Saved to favorites',
      });
    } catch {
      showToast({ body: 'Failed to update favorite status', type: 'error' });
    }
  };

  return (
    <ProductOfferCard
      name={deal.name}
      platform={deal.platform}
      mrp={deal.mrp}
      price={deal.price}
      discountPct={deal.discount_pct}
      url={deal.url}
      imageUrl={deal.image_url}
      isFavorite={deal.is_favorite}
      isFavoriteDisabled={toggleFavorite.isPending}
      onToggleFavorite={handleToggleFavorite}
    />
  );
}
