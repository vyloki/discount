'use client';

import { Suspense, useMemo, useState, FormEvent } from 'react';
import { useSearchParams } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { StackItem } from '@astryxdesign/core/Stack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Button } from '@astryxdesign/core/Button';
import { Badge } from '@astryxdesign/core/Badge';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import {
  MagnifyingGlassIcon,
  SparklesIcon,
  ArrowTopRightOnSquareIcon,
} from '@heroicons/react/24/outline';
import api from '@/lib/api';
import { formatCurrency } from '@/lib/utils';
import { resolveProductUrl } from '@/lib/platforms';
import { SearchResultCard, SearchResult } from '@/components/search/search-result-card';

const QUICK_TERMS = ['Mango', 'iPhone 16', 'Coca Cola', 'Basmati Rice', 'Amul Butter'];

interface SearchResponse {
  query: string;
  total: number;
  results: SearchResult[];
  cheapest?: {
    platform: string;
    name: string;
    price: number;
  } | null;
}

function SearchContentInner({ initialQuery }: { initialQuery: string }) {
  const [query, setQuery] = useState(initialQuery);
  const [submittedQuery, setSubmittedQuery] = useState(initialQuery.trim());

  const searchQuery = useQuery({
    queryKey: ['product-search', submittedQuery],
    queryFn: async () => {
      const response = await api.get('/search/', { params: { q: submittedQuery } });
      return response.data as SearchResponse;
    },
    enabled: submittedQuery.length > 0,
    staleTime: 30 * 1000,
  });

  const runSearch = (term: string) => {
    const trimmed = term.trim();
    if (!trimmed) return;
    setQuery(trimmed);
    setSubmittedQuery(trimmed);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    runSearch(query);
  };

  const searchResponse = searchQuery.data;
  const isSearching = searchQuery.isFetching;

  const sortedResults = useMemo(() => {
    const items = searchResponse?.results ?? [];
    return [...items].sort((a, b) => {
      if (a.is_cheapest && !b.is_cheapest) return -1;
      if (!a.is_cheapest && b.is_cheapest) return 1;
      return a.price - b.price;
    });
  }, [searchResponse]);

  const cheapestResult = useMemo(
    () => sortedResults.find((item) => item.is_cheapest) ?? sortedResults[0],
    [sortedResults]
  );

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Price Compare</Heading>
        <Text color="secondary">
          Compare live prices side-by-side across BigBasket, Amazon, Flipkart Minutes, Zepto, Blinkit, and Instamart
        </Text>
      </VStack>

      <Card padding={4}>
        <VStack gap={3}>
          <form onSubmit={handleSubmit}>
            <HStack gap={3} vAlign="center" wrap="wrap">
              <StackItem size="fill">
                <TextInput
                  label="Search product name"
                  isLabelHidden
                  type="search"
                  width="100%"
                  placeholder="Search for an item (e.g. Amul Butter, Basmati Rice, Mango)..."
                  value={query}
                  onChange={setQuery}
                  onEnter={() => runSearch(query)}
                  startIcon={<Icon icon={MagnifyingGlassIcon} />}
                  hasClear
                />
              </StackItem>
              <Button
                type="submit"
                variant="primary"
                isLoading={isSearching}
                isDisabled={!query.trim()}
                label={isSearching ? 'Searching...' : 'Compare Prices'}
                icon={<Icon icon={MagnifyingGlassIcon} size="sm" />}
              />
            </HStack>
          </form>

          <HStack gap={2} wrap="wrap" vAlign="center">
            <Text size="xsm" color="secondary" weight="medium">
              Quick compare:
            </Text>
            {QUICK_TERMS.map((term) => (
              <Button
                key={term}
                label={term}
                size="sm"
                variant={query.toLowerCase() === term.toLowerCase() ? 'secondary' : 'ghost'}
                onClick={() => runSearch(term)}
              />
            ))}
          </HStack>
        </VStack>
      </Card>

      {isSearching ? (
        <Grid columns={{ minWidth: 260, max: 4 }} gap={5}>
          {Array.from({ length: 4 }).map((_, idx) => (
            <Card key={idx} padding={4}>
              <VStack gap={3}>
                <Skeleton width={100} height={22} />
                <Skeleton height={160} index={idx} />
                <Skeleton height={18} width="80%" index={idx} />
                <Skeleton height={24} width="45%" index={idx} />
                <Skeleton height={32} index={idx} />
              </VStack>
            </Card>
          ))}
        </Grid>
      ) : searchQuery.isError ? (
        <Card padding={6}>
          <EmptyState
            icon={<Icon icon={MagnifyingGlassIcon} size="lg" />}
            title="Search failed"
            description="Unable to reach one or more platform scrapers. Please try again shortly."
            actions={
              <Button
                label="Retry Search"
                variant="primary"
                onClick={() => searchQuery.refetch()}
              />
            }
          />
        </Card>
      ) : !searchResponse ? (
        <Card padding={6}>
          <EmptyState
            icon={<Icon icon={MagnifyingGlassIcon} size="lg" />}
            title="Search any grocery or retail item"
            description="Enter a product above or click a quick suggestion to query all platforms simultaneously and find the lowest price."
          />
        </Card>
      ) : sortedResults.length === 0 ? (
        <Card padding={6}>
          <EmptyState
            icon={<Icon icon={MagnifyingGlassIcon} size="lg" />}
            title={`No results for "${searchResponse.query}"`}
            description="Try a shorter product name or one of the suggested items above."
          />
        </Card>
      ) : (
        <VStack gap={5}>
          {searchResponse.cheapest && cheapestResult && (
            <Card variant="green" padding={4}>
              <HStack hAlign="between" vAlign="center" wrap="wrap" gap={4}>
                <VStack gap={1}>
                  <HStack gap={2} vAlign="center">
                    <Badge
                      variant="success"
                      icon={<Icon icon={SparklesIcon} size="sm" />}
                      label="Best Price Found"
                    />
                    <Badge variant="neutral" label={searchResponse.cheapest.platform} />
                  </HStack>
                  <Text weight="semibold" size="base">
                    {searchResponse.cheapest.name}
                  </Text>
                </VStack>

                <HStack gap={4} vAlign="center">
                  <Text size="xl" weight="bold" hasTabularNumbers>
                    {formatCurrency(searchResponse.cheapest.price)}
                  </Text>
                  <Button
                    label="Buy Cheapest"
                    variant="primary"
                    size="sm"
                    href={resolveProductUrl(
                      cheapestResult.url,
                      cheapestResult.platform,
                      cheapestResult.name
                    )}
                    target="_blank"
                    rel="noopener noreferrer"
                    endContent={<Icon icon={ArrowTopRightOnSquareIcon} size="sm" />}
                  />
                </HStack>
              </HStack>
            </Card>
          )}

          <HStack hAlign="between" vAlign="center">
            <Text size="sm" color="secondary">
              Showing {sortedResults.length} results for &quot;{searchResponse.query}&quot; sorted by lowest price
            </Text>
          </HStack>

          <Grid columns={{ minWidth: 260, max: 4 }} gap={5}>
            {sortedResults.map((result, idx) => (
              <SearchResultCard
                key={`${result.platform}-${result.name}-${idx}`}
                result={result}
              />
            ))}
          </Grid>
        </VStack>
      )}
    </VStack>
  );
}

function SearchContent() {
  const searchParams = useSearchParams();
  const urlQuery = searchParams.get('q') ?? '';
  return <SearchContentInner key={urlQuery} initialQuery={urlQuery} />;
}

export default function SearchPage() {
  return (
    <Suspense
      fallback={
        <VStack gap={4}>
          <Skeleton height={48} width={240} />
          <Skeleton height={110} />
        </VStack>
      }
    >
      <SearchContent />
    </Suspense>
  );
}
