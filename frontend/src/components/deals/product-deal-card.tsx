'use client';

import { useState, ReactNode } from 'react';
import { Card } from '@astryxdesign/core/Card';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { StackItem } from '@astryxdesign/core/Stack';
import { AspectRatio } from '@astryxdesign/core/AspectRatio';
import { Center } from '@astryxdesign/core/Center';
import { Divider } from '@astryxdesign/core/Divider';
import { Text } from '@astryxdesign/core/Text';
import { Button } from '@astryxdesign/core/Button';
import { Icon } from '@astryxdesign/core/Icon';
import { MediaTheme } from '@astryxdesign/core/theme';
import {
  TagIcon,
  ArrowTopRightOnSquareIcon,
  HeartIcon as HeartIconOutline,
} from '@heroicons/react/24/outline';
import { HeartIcon as HeartIconSolid } from '@heroicons/react/24/solid';
import {
  cleanProductTitle,
  formatCurrency,
  formatDiscount,
} from '@/lib/utils';
import {
  getPlatformMeta,
  resolveProductUrl,
  shouldCoverImage,
  upgradeImageUrl,
} from '@/lib/platforms';

export interface ProductOfferCardProps {
  name: string;
  platform: string;
  mrp: number;
  price: number;
  discountPct: number;
  url?: string;
  imageUrl?: string;
  topBanner?: ReactNode;
  headerAction?: ReactNode;
  isFavorite?: boolean;
  isFavoriteDisabled?: boolean;
  onToggleFavorite?: () => void;
  actionLabel?: string;
  isHighlighted?: boolean;
}

export function ProductOfferCard({
  name,
  platform,
  mrp,
  price,
  discountPct,
  url,
  imageUrl,
  topBanner,
  headerAction,
  isFavorite,
  isFavoriteDisabled,
  onToggleFavorite,
  actionLabel = 'View Deal',
  isHighlighted = false,
}: ProductOfferCardProps) {
  const upgradedUrl = upgradeImageUrl(imageUrl);
  const [imgStage, setImgStage] = useState<'upgraded' | 'original' | 'error'>(
    'upgraded'
  );

  const activeImageUrl =
    imgStage === 'upgraded'
      ? upgradedUrl
      : imgStage === 'original'
        ? imageUrl
        : undefined;

  const platformMeta = getPlatformMeta(platform);
  const productUrl = resolveProductUrl(url, platform, name);
  const { title, quantity } = cleanProductTitle(name);
  const useCover = shouldCoverImage(imageUrl);

  const handleImageError = () => {
    if (imgStage === 'upgraded' && imageUrl && upgradedUrl !== imageUrl) {
      setImgStage('original');
      return;
    }
    setImgStage('error');
  };

  return (
    <Card
      padding={0}
      elevation={isHighlighted ? 'med' : 'low'}
      variant={isHighlighted ? 'green' : 'default'}
      height="100%"
    >
      <VStack gap={0} height="100%">
        <div className="relative bg-white">
          <a
            href={productUrl}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={title}
            className="block"
          >
            <AspectRatio ratio={4 / 3} fit={useCover ? 'cover' : 'contain'}>
              {activeImageUrl ? (
                // eslint-disable-next-line @next/next/no-img-element -- Dynamic external CDN URLs from multiple retailers
                <img
                  src={activeImageUrl}
                  alt={title}
                  loading="lazy"
                  className={useCover ? undefined : 'p-3'}
                  onError={handleImageError}
                />
              ) : (
                <Center axis="both">
                  <Icon icon={TagIcon} size="lg" color="secondary" />
                </Center>
              )}
            </AspectRatio>
          </a>

          {discountPct > 0 && (
            <div className="pointer-events-none absolute top-2.5 left-2.5">
              <span className="inline-flex items-center rounded-md bg-red-600/95 px-2 py-0.5 text-xs font-bold tracking-tight text-white shadow-sm">
                {formatDiscount(discountPct)}
              </span>
            </div>
          )}

          {onToggleFavorite ? (
            <div className="absolute top-2.5 right-2.5 rounded-full bg-zinc-900/75 backdrop-blur-xs">
              <MediaTheme mode="dark">
                <Button
                  label={
                    isFavorite
                      ? `Remove ${title} from favorites`
                      : `Save ${title} to favorites`
                  }
                  tooltip={
                    isFavorite ? 'Remove from favorites' : 'Save to favorites'
                  }
                  variant="ghost"
                  size="sm"
                  isIconOnly
                  isDisabled={isFavoriteDisabled}
                  icon={
                    <Icon
                      icon={isFavorite ? HeartIconSolid : HeartIconOutline}
                      color={isFavorite ? 'red' : 'primary'}
                    />
                  }
                  onClick={onToggleFavorite}
                />
              </MediaTheme>
            </div>
          ) : (
            headerAction && (
              <div className="absolute top-2.5 right-2.5 rounded-full bg-zinc-900/75 backdrop-blur-xs">
                <MediaTheme mode="dark">{headerAction}</MediaTheme>
              </div>
            )
          )}
        </div>

        <Divider />

        <StackItem size="fill">
          <VStack gap={2} padding={4} justify="between" height="100%">
            <VStack gap={1.5}>
              {topBanner}

              <HStack gap={1.5} vAlign="center">
                <span
                  aria-hidden="true"
                  className={`h-1.5 w-1.5 shrink-0 rounded-full ${platformMeta.dotClass}`}
                />
                <Text size="xsm" color="secondary" maxLines={1}>
                  {quantity
                    ? `${platformMeta.label} · ${quantity}`
                    : platformMeta.label}
                </Text>
              </HStack>

              <a
                href={productUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="hover:underline"
              >
                <Text weight="medium" size="sm" maxLines={2}>
                  {title}
                </Text>
              </a>
            </VStack>

            <HStack hAlign="between" vAlign="center" gap={2}>
              <HStack gap={2} vAlign="center" wrap="wrap">
                <Text size="lg" weight="bold" hasTabularNumbers>
                  {formatCurrency(price)}
                </Text>
                {mrp > price && (
                  <Text
                    size="xsm"
                    color="secondary"
                    hasStrikethrough
                    hasTabularNumbers
                  >
                    {formatCurrency(mrp)}
                  </Text>
                )}
              </HStack>

              <Button
                label={actionLabel}
                tooltip={actionLabel}
                variant={isHighlighted ? 'primary' : 'secondary'}
                size="sm"
                isIconOnly
                className="rounded-full"
                href={productUrl}
                target="_blank"
                rel="noopener noreferrer"
                icon={<Icon icon={ArrowTopRightOnSquareIcon} size="sm" />}
              />
            </HStack>
          </VStack>
        </StackItem>
      </VStack>
    </Card>
  );
}
