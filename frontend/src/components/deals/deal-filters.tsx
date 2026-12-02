'use client';

import { ReactNode, useEffect, useRef, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Selector } from '@astryxdesign/core/Selector';
import { Popover } from '@astryxdesign/core/Popover';
import { List, ListItem } from '@astryxdesign/core/List';
import { Divider } from '@astryxdesign/core/Divider';
import { Button } from '@astryxdesign/core/Button';
import { Badge } from '@astryxdesign/core/Badge';
import { Icon } from '@astryxdesign/core/Icon';
import { Text } from '@astryxdesign/core/Text';
import {
  MagnifyingGlassIcon,
  ArrowsUpDownIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline';
import { PLATFORM_SELECTOR_OPTIONS, getPlatformMeta } from '@/lib/platforms';

export interface FilterParams {
  search?: string;
  platform?: string;
  min_discount?: number;
  max_discount?: number;
  sort: 'discount_desc' | 'price_asc' | 'recent';
}

interface DealFiltersProps {
  onFilterChange: (filters: FilterParams) => void;
  endAction?: ReactNode;
}

const SORT_OPTIONS = [
  { value: 'discount_desc', label: 'Highest Discount' },
  { value: 'price_asc', label: 'Lowest Price' },
  { value: 'recent', label: 'Recently Added' },
];

type DiscountPresetId = 'above_50' | '50_80' | '70_80' | '90_plus' | 'custom';

interface DiscountPreset {
  id: Exclude<DiscountPresetId, 'custom'>;
  label: string;
  min: number;
  max?: number;
}

const DISCOUNT_PRESETS: DiscountPreset[] = [
  { id: 'above_50', label: 'Above 50%', min: 50 },
  { id: '50_80', label: '50-80%', min: 50, max: 80 },
  { id: '70_80', label: '70-80%', min: 70, max: 80 },
  { id: '90_plus', label: '90%', min: 90 },
];

export function DealFilters({ onFilterChange, endAction }: DealFiltersProps) {
  const [search, setSearch] = useState('');
  const [platform, setPlatform] = useState('all');
  const [sort, setSort] = useState<'discount_desc' | 'price_asc' | 'recent'>('discount_desc');
  const [discountPreset, setDiscountPreset] = useState<DiscountPresetId>('above_50');
  const [minDiscount, setMinDiscount] = useState<number>(50);
  const [maxDiscount, setMaxDiscount] = useState<number | undefined>(undefined);
  const [customDiscount, setCustomDiscount] = useState('');
  const [isDiscountMenuOpen, setIsDiscountMenuOpen] = useState(false);

  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearPendingSearch = () => {
    if (debounceRef.current) {
      clearTimeout(debounceRef.current);
      debounceRef.current = null;
    }
  };

  useEffect(() => clearPendingSearch, []);

  const emitChange = (overrides?: Partial<{
    search: string;
    platform: string;
    sort: 'discount_desc' | 'price_asc' | 'recent';
    minDiscount: number;
    maxDiscount: number | undefined;
  }>) => {
    const nextSearch = (overrides?.search ?? search).trim();
    const nextPlatform = overrides?.platform ?? platform;
    const nextSort = overrides?.sort ?? sort;
    const nextMin = overrides?.minDiscount ?? minDiscount;
    const nextMax =
      overrides && 'maxDiscount' in overrides ? overrides.maxDiscount : maxDiscount;

    onFilterChange({
      search: nextSearch || undefined,
      platform: nextPlatform !== 'all' ? nextPlatform : undefined,
      min_discount: nextMin,
      max_discount: nextMax,
      sort: nextSort,
    });
  };

  const handlePlatformChange = (value: string | null) => {
    const nextPlatform = value || 'all';
    setPlatform(nextPlatform);
    clearPendingSearch();
    emitChange({ platform: nextPlatform });
  };

  const handleSortChange = (value: string | null) => {
    const typed = (value || 'discount_desc') as FilterParams['sort'];
    setSort(typed);
    clearPendingSearch();
    emitChange({ sort: typed });
  };

  const handleSearchChange = (value: string) => {
    setSearch(value);
    clearPendingSearch();
    if (value === '') {
      emitChange({ search: '' });
      return;
    }
    debounceRef.current = setTimeout(() => {
      emitChange({ search: value });
    }, 350);
  };

  const handleSearchSubmit = () => {
    clearPendingSearch();
    emitChange();
  };

  const handleSelectPreset = (preset: DiscountPreset) => {
    setDiscountPreset(preset.id);
    setMinDiscount(preset.min);
    setMaxDiscount(preset.max);
    setCustomDiscount('');
    setIsDiscountMenuOpen(false);
    clearPendingSearch();
    emitChange({ minDiscount: preset.min, maxDiscount: preset.max });
  };

  const handleCustomDiscountChange = (raw: string) => {
    const digits = raw.replace(/\D/g, '');
    clearPendingSearch();

    if (digits === '') {
      setCustomDiscount('');
      setDiscountPreset('above_50');
      setMinDiscount(50);
      setMaxDiscount(undefined);
      emitChange({ minDiscount: 50, maxDiscount: undefined });
      return;
    }

    const clamped = Math.min(100, Math.max(0, Number(digits)));
    setCustomDiscount(String(clamped));
    setDiscountPreset('custom');
    setMinDiscount(clamped);
    setMaxDiscount(undefined);
    emitChange({ minDiscount: clamped, maxDiscount: undefined });
  };

  const handleReset = () => {
    clearPendingSearch();
    setSearch('');
    setPlatform('all');
    setSort('discount_desc');
    setDiscountPreset('above_50');
    setMinDiscount(50);
    setMaxDiscount(undefined);
    setCustomDiscount('');
    onFilterChange({
      min_discount: 50,
      max_discount: undefined,
      sort: 'discount_desc',
    });
  };

  const discountButtonLabel =
    discountPreset === 'custom' && customDiscount !== ''
      ? `${customDiscount}%+`
      : (DISCOUNT_PRESETS.find((p) => p.id === discountPreset)?.label ?? 'Above 50%');

  const hasActiveFilters = Boolean(search.trim() || platform !== 'all');

  return (
    <VStack gap={3}>
      <HStack gap={2} wrap="wrap" vAlign="center" hAlign="between">
        <HStack gap={2} wrap="wrap" vAlign="center">
          <TextInput
            label="Search products"
            isLabelHidden
            type="search"
            size="sm"
            placeholder="Search..."
            width={210}
            value={search}
            onChange={handleSearchChange}
            onEnter={handleSearchSubmit}
            startIcon={<Icon icon={MagnifyingGlassIcon} />}
            hasClear
          />

          <Selector
            label="Platform"
            isLabelHidden
            size="sm"
            variant="ghost"
            options={PLATFORM_SELECTOR_OPTIONS}
            value={platform}
            onChange={handlePlatformChange}
          />

          <Selector
            label="Sort deals"
            isLabelHidden
            size="sm"
            variant="ghost"
            options={SORT_OPTIONS}
            value={sort}
            onChange={handleSortChange}
            startIcon={<Icon icon={ArrowsUpDownIcon} size="sm" />}
          />
        </HStack>

        <HStack gap={2} vAlign="center">
          <Popover
            label="Discount percentage"
            isOpen={isDiscountMenuOpen}
            onOpenChange={setIsDiscountMenuOpen}
            placement="below"
            alignment="end"
            width={210}
            padding={2}
            content={
              <VStack gap={2}>
                <List density="compact" edge="flush">
                  {DISCOUNT_PRESETS.map((preset) => (
                    <ListItem
                      key={preset.id}
                      label={preset.label}
                      isSelected={discountPreset === preset.id}
                      endContent={
                        discountPreset === preset.id ? (
                          <Icon icon="check" size="sm" color="accent" />
                        ) : undefined
                      }
                      onClick={() => handleSelectPreset(preset)}
                    />
                  ))}
                </List>
                <Divider />
                <TextInput
                  label="Custom %"
                  size="sm"
                  inputMode="numeric"
                  placeholder="Enter % (e.g. 65)"
                  value={customDiscount}
                  onChange={handleCustomDiscountChange}
                  onEnter={() => setIsDiscountMenuOpen(false)}
                  hasClear
                  width="100%"
                />
              </VStack>
            }
          >
            <Button
              label={discountButtonLabel}
              variant="secondary"
              size="sm"
              endContent={<Icon icon="chevronDown" size="sm" />}
            />
          </Popover>

          {endAction}
        </HStack>
      </HStack>

      {hasActiveFilters && (
        <HStack gap={2} wrap="wrap" vAlign="center">
          <Text size="xsm" color="secondary" weight="medium">
            Active filters:
          </Text>
          {search.trim() && (
            <Badge variant="info" label={`Search: ${search.trim()}`} />
          )}
          {platform !== 'all' && (
            <Badge
              variant="info"
              label={`Platform: ${getPlatformMeta(platform).label}`}
            />
          )}
          <Button
            label="Clear all"
            variant="ghost"
            size="sm"
            icon={<Icon icon={XMarkIcon} size="sm" />}
            onClick={handleReset}
          />
        </HStack>
      )}
    </VStack>
  );
}
