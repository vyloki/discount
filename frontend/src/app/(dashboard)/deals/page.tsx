'use client';

import { useState, useMemo } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Button } from '@astryxdesign/core/Button';
import { Pagination } from '@astryxdesign/core/Pagination';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { AspectRatio } from '@astryxdesign/core/AspectRatio';
import { Divider } from '@astryxdesign/core/Divider';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import { VisuallyHidden } from '@astryxdesign/core/VisuallyHidden';
import { useToast } from '@astryxdesign/core/Toast';
import {
  BoltIcon,
  ShoppingBagIcon,
  ExclamationCircleIcon,
} from '@heroicons/react/24/outline';
import { useDeals, useDealCategories, useTriggerScan } from '@/hooks/use-deals';
import { Deal } from '@/types';
import { DealCard } from '@/components/deals/deal-card';
import { DealFilters, FilterParams } from '@/components/deals/deal-filters';
import { CategoryChips, CategoryItem } from '@/components/deals/category-chips';

export default function DealsPage() {
  const showToast = useToast();
  const [filters, setFilters] = useState<FilterParams>({
    min_discount: 50,
    sort: 'discount_desc',
  });
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [page, setPage] = useState(1);

  const dealsQuery = useDeals({
    ...filters,
    category: selectedCategory ?? undefined,
    page,
    limit: 20,
  });

  const categoriesQuery = useDealCategories({
    min_discount: filters.min_discount,
    max_discount: filters.max_discount,
    platform: filters.platform,
    search: filters.search,
  });

  const triggerScan = useTriggerScan();

  const deals: Deal[] = dealsQuery.data?.data ?? [];
  const totalDeals: number = dealsQuery.data?.total ?? 0;
  const totalPages: number = dealsQuery.data?.total_pages ?? 1;
  const categories: CategoryItem[] = useMemo(
    () => (Array.isArray(categoriesQuery.data) ? categoriesQuery.data : []),
    [categoriesQuery.data]
  );

  const totalCategoryCount = useMemo(() => {
    if (selectedCategory === null) return totalDeals;
    if (categories.length === 0) return totalDeals;
    return categories.reduce((sum, item) => sum + (item.count || 0), 0);
  }, [selectedCategory, categories, totalDeals]);

  const handleFilterChange = (nextFilters: FilterParams) => {
    setFilters(nextFilters);
    setPage(1);
  };

  const handleCategorySelect = (category: string | null) => {
    setSelectedCategory(category);
    setPage(1);
  };

  const handleScan = async () => {
    try {
      await triggerScan.mutateAsync({
        threshold: filters.min_discount,
        max_discount: filters.max_discount,
      });
      showToast({ body: 'Live scan completed! Deal list refreshed.' });
    } catch {
      showToast({
        body: 'Failed to trigger live scan. Check scraper logs for details.',
        type: 'error',
      });
    }
  };

  return (
    <VStack gap={5}>
      <VisuallyHidden as="h1">Deals</VisuallyHidden>

      <DealFilters
        onFilterChange={handleFilterChange}
        endAction={
          <Button
            label={triggerScan.isPending ? 'Scanning...' : 'Scan'}
            tooltip="Scan live deals"
            variant="primary"
            size="sm"
            isLoading={triggerScan.isPending}
            icon={<Icon icon={BoltIcon} size="sm" />}
            onClick={handleScan}
          />
        }
      />

      <CategoryChips
        categories={categories}
        selected={selectedCategory}
        onSelect={handleCategorySelect}
        totalCount={totalCategoryCount}
      />

      {dealsQuery.isLoading ? (
        <Grid columns={{ minWidth: 260, max: 4 }} gap={5}>
          {Array.from({ length: 8 }).map((_, idx) => (
            <Card key={idx} padding={0}>
              <VStack gap={0}>
                <AspectRatio ratio={4 / 3}>
                  <Skeleton radius="none" index={idx % 4} />
                </AspectRatio>
                <Divider />
                <VStack gap={2} padding={4}>
                  <Skeleton width={96} height={14} radius={1} index={idx % 4} />
                  <Skeleton height={18} width="90%" radius={1} index={idx % 4} />
                  <Skeleton height={18} width="65%" radius={1} index={idx % 4} />
                  <HStack hAlign="between" vAlign="center">
                    <Skeleton width={95} height={24} radius={1} index={idx % 4} />
                    <Skeleton
                      width={32}
                      height={32}
                      radius="rounded"
                      index={idx % 4}
                    />
                  </HStack>
                </VStack>
              </VStack>
            </Card>
          ))}
        </Grid>
      ) : dealsQuery.isError ? (
        <Card padding={6}>
          <EmptyState
            icon={<Icon icon={ExclamationCircleIcon} size="lg" />}
            title="Unable to load deals"
            description="We ran into a problem fetching deals from the API. Check your session and try again."
            actions={
              <Button
                label="Retry"
                variant="primary"
                onClick={() => dealsQuery.refetch()}
              />
            }
          />
        </Card>
      ) : deals.length === 0 ? (
        <Card padding={6}>
          <EmptyState
            icon={<Icon icon={ShoppingBagIcon} size="lg" />}
            title="No matching deals found"
            description="Try adjusting your filters, picking another category, or running a fresh live scan."
            actions={
              <Button
                label="Scan"
                tooltip="Scan live deals"
                variant="primary"
                size="sm"
                isLoading={triggerScan.isPending}
                onClick={handleScan}
              />
            }
          />
        </Card>
      ) : (
        <VStack gap={6}>
          <Grid columns={{ minWidth: 260, max: 4 }} gap={5}>
            {deals.map((deal) => (
              <DealCard key={deal.id} deal={deal} />
            ))}
          </Grid>

          {totalPages > 1 && (
            <HStack hAlign="center">
              <Pagination
                page={page}
                totalPages={totalPages}
                onChange={setPage}
              />
            </HStack>
          )}
        </VStack>
      )}
    </VStack>
  );
}
