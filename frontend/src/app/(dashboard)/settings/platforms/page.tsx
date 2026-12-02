'use client';

import { useState, useMemo } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Badge } from '@astryxdesign/core/Badge';
import { Switch } from '@astryxdesign/core/Switch';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { Button } from '@astryxdesign/core/Button';
import { Divider } from '@astryxdesign/core/Divider';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import { CheckIcon } from '@heroicons/react/24/outline';
import { usePlatformSettings, useUpdatePlatformSettings } from '@/hooks/use-settings';
import { PlatformSettings } from '@/types';
import { PLATFORMS, getPlatformMeta, normalizePlatformKey } from '@/lib/platforms';
import { SettingsNav } from '@/components/settings/settings-nav';

const CATEGORY_OPTIONS = [
  { id: 'vegetables_fruits', label: 'Vegetables & Fruits' },
  { id: 'dairy_eggs', label: 'Dairy & Eggs' },
  { id: 'drinks_beverages', label: 'Drinks & Beverages' },
  { id: 'snacks_munchies', label: 'Snacks & Munchies' },
  { id: 'packaged_food', label: 'Packaged Food' },
  { id: 'staples', label: 'Staples' },
  { id: 'meat_seafood', label: 'Meat & Seafood' },
  { id: 'personal_care', label: 'Personal Care' },
];

function PlatformPreferencesForm({
  initialConfigs,
}: {
  initialConfigs: PlatformSettings[];
}) {
  const showToast = useToast();
  const updateMutation = useUpdatePlatformSettings();
  const [configs, setConfigs] = useState<PlatformSettings[]>(initialConfigs);

  const togglePlatformEnabled = (platformId: string, enabled: boolean) => {
    setConfigs((prev) =>
      prev.map((item) =>
        normalizePlatformKey(item.platform) === platformId
          ? { ...item, enabled }
          : item
      )
    );
  };

  const toggleCategory = (platformId: string, categoryId: string, checked: boolean) => {
    setConfigs((prev) =>
      prev.map((item) => {
        if (normalizePlatformKey(item.platform) !== platformId) return item;
        const nextCategories = checked
          ? Array.from(new Set([...item.categories_enabled, categoryId]))
          : item.categories_enabled.filter((c) => c !== categoryId);
        return { ...item, categories_enabled: nextCategories };
      })
    );
  };

  const handleSave = async () => {
    try {
      await updateMutation.mutateAsync(configs);
      showToast({ body: 'Platform preferences saved!' });
    } catch {
      showToast({ body: 'Failed to save platform preferences.', type: 'error' });
    }
  };

  return (
    <VStack gap={5}>
      <Grid columns={{ minWidth: 260, max: 2 }} gap={4}>
        {configs.map((config) => {
          const meta = getPlatformMeta(config.platform);
          return (
            <Card key={meta.id} padding={5}>
              <VStack gap={4}>
                <HStack hAlign="between" vAlign="center" gap={3}>
                  <VStack gap={1}>
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Badge variant={meta.badgeVariant} label={meta.label} />
                      <Badge
                        variant={config.enabled ? 'success' : 'neutral'}
                        label={config.enabled ? 'Active' : 'Paused'}
                      />
                    </HStack>
                    <Text size="xsm" color="secondary">
                      {meta.description}
                    </Text>
                  </VStack>

                  <Switch
                    label={`Enable ${meta.label}`}
                    isLabelHidden
                    value={config.enabled}
                    onChange={(val) => togglePlatformEnabled(meta.id, val)}
                  />
                </HStack>

                <Divider />

                <VStack gap={2}>
                  <Text size="xsm" weight="semibold" color="secondary">
                    Monitored Categories
                  </Text>
                  <Grid columns={{ minWidth: 140, max: 2 }} gap={2}>
                    {CATEGORY_OPTIONS.map((cat) => (
                      <CheckboxInput
                        key={cat.id}
                        label={cat.label}
                        size="sm"
                        isDisabled={!config.enabled}
                        value={config.categories_enabled.includes(cat.id)}
                        onChange={(checked) => toggleCategory(meta.id, cat.id, checked)}
                      />
                    ))}
                  </Grid>
                </VStack>
              </VStack>
            </Card>
          );
        })}
      </Grid>

      <HStack hAlign="end">
        <Button
          variant="primary"
          isLoading={updateMutation.isPending}
          label={updateMutation.isPending ? 'Saving...' : 'Save Platform Preferences'}
          icon={<Icon icon={CheckIcon} size="sm" />}
          onClick={handleSave}
        />
      </HStack>
    </VStack>
  );
}

export default function PlatformsPage() {
  const settingsQuery = usePlatformSettings();

  const mergedConfigs = useMemo(() => {
    const saved = Array.isArray(settingsQuery.data) ? settingsQuery.data : [];
    const byKey = new Map(
      saved.map((entry) => [normalizePlatformKey(entry.platform), entry])
    );

    return PLATFORMS.map((platform) => {
      const existing = byKey.get(platform.id);
      if (existing) {
        return {
          ...existing,
          platform: platform.label,
        };
      }
      return {
        platform: platform.label,
        enabled: platform.id === 'amazon' || platform.id === 'flipkart_minutes' || platform.id === 'bigbasket',
        categories_enabled: ['vegetables_fruits', 'dairy_eggs', 'staples'],
      };
    });
  }, [settingsQuery.data]);

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Platforms</Heading>
        <Text color="secondary">
          Enable or pause individual commerce scrapers and pick monitored product categories
        </Text>
      </VStack>

      <SettingsNav />

      {settingsQuery.isLoading ? (
        <Grid columns={{ minWidth: 260, max: 2 }} gap={4}>
          {Array.from({ length: 4 }).map((_, idx) => (
            <Card key={idx} padding={5}>
              <VStack gap={3}>
                <Skeleton height={24} width="45%" index={idx} />
                <Skeleton height={16} width="80%" index={idx} />
                <Skeleton height={120} index={idx} />
              </VStack>
            </Card>
          ))}
        </Grid>
      ) : (
        <PlatformPreferencesForm
          key={settingsQuery.dataUpdatedAt}
          initialConfigs={mergedConfigs}
        />
      )}
    </VStack>
  );
}
