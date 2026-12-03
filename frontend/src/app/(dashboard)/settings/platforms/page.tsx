'use client';

import { useState, useMemo } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Badge } from '@astryxdesign/core/Badge';
import { StatusDot, StatusDotVariant } from '@astryxdesign/core/StatusDot';
import { Switch } from '@astryxdesign/core/Switch';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Button } from '@astryxdesign/core/Button';
import { Divider } from '@astryxdesign/core/Divider';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import {
  CheckIcon,
  ArrowPathIcon,
  ClipboardDocumentIcon,
  KeyIcon,
  ShieldCheckIcon,
  TrashIcon,
} from '@heroicons/react/24/outline';
import {
  usePlatformSettings,
  useUpdatePlatformSettings,
  usePlatformSessions,
  useSyncToken,
  useRotateSyncToken,
  useUpdatePlatformSession,
  useDeletePlatformSession,
  useValidatePlatformSessions,
} from '@/hooks/use-settings';
import { PlatformSettings, PlatformSessionInfo } from '@/types';
import { PLATFORMS, getPlatformMeta, normalizePlatformKey } from '@/lib/platforms';
import { formatDate } from '@/lib/utils';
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

function getSessionStatusDisplay(session: PlatformSessionInfo): {
  badge: 'success' | 'error' | 'warning' | 'info' | 'neutral';
  dot: StatusDotVariant;
  label: string;
} {
  const s = (session.status || '').toLowerCase();
  if (s === 'valid') {
    return { badge: 'success', dot: 'success', label: 'Valid' };
  }
  if (s === 'expired') {
    return { badge: 'error', dot: 'error', label: 'Expired' };
  }
  if (s === 'missing') {
    return { badge: 'warning', dot: 'warning', label: 'Missing Cookie' };
  }
  if (s === 'optional') {
    return { badge: 'info', dot: 'accent', label: 'Guest Mode' };
  }
  return {
    badge: session.has_cookie ? 'neutral' : 'warning',
    dot: session.has_cookie ? 'accent' : 'warning',
    label: session.has_cookie ? 'Synced (Unverified)' : 'Not Configured',
  };
}

function CookieVaultSection() {
  const showToast = useToast();
  const sessionsQuery = usePlatformSessions();
  const syncTokenQuery = useSyncToken();
  const rotateTokenMutation = useRotateSyncToken();
  const updateSessionMutation = useUpdatePlatformSession();
  const deleteSessionMutation = useDeletePlatformSession();
  const validateMutation = useValidatePlatformSessions();

  const [showToken, setShowToken] = useState(false);
  const [editingPlatform, setEditingPlatform] = useState<string | null>(null);
  const [cookieDraft, setCookieDraft] = useState('');
  const [validatingPlatform, setValidatingPlatform] = useState<string | null>(null);

  const resolvedSyncEndpoint = useMemo(() => {
    if (syncTokenQuery.data?.sync_endpoint) {
      return syncTokenQuery.data.sync_endpoint;
    }
    if (typeof window !== 'undefined') {
      if (window.location.port === '3000') {
        return 'http://localhost:8000/api/sessions/sync';
      }
      return `${window.location.origin}/api/sessions/sync`;
    }
    return '/api/sessions/sync';
  }, [syncTokenQuery.data?.sync_endpoint]);

  const copyText = async (value: string, label: string) => {
    try {
      await navigator.clipboard.writeText(value);
      showToast({ body: `${label} copied to clipboard.` });
    } catch {
      showToast({ body: `Could not copy ${label}.`, type: 'error' });
    }
  };

  const handleValidateAll = async () => {
    setValidatingPlatform('all');
    try {
      const results = await validateMutation.mutateAsync(undefined);
      const okCount = results.filter((r) => r.valid).length;
      showToast({
        body: `Validated ${results.length} platforms (${okCount} active).`,
      });
    } catch {
      showToast({ body: 'Failed to validate sessions.', type: 'error' });
    } finally {
      setValidatingPlatform(null);
    }
  };

  const handleValidateOne = async (platform: string) => {
    setValidatingPlatform(platform);
    try {
      const [res] = await validateMutation.mutateAsync(platform);
      showToast({
        body: `${res.display_name}: ${res.message}`,
        type: res.valid ? 'info' : 'error',
      });
    } catch {
      showToast({ body: `Validation failed for ${platform}.`, type: 'error' });
    } finally {
      setValidatingPlatform(null);
    }
  };

  const handleSaveCookie = async (platform: string) => {
    if (!cookieDraft.trim()) {
      showToast({ body: 'Paste a Cookie header first.', type: 'error' });
      return;
    }
    try {
      const updated = await updateSessionMutation.mutateAsync({
        platform,
        cookie_header: cookieDraft.trim(),
        validate_after_save: true,
      });
      setEditingPlatform(null);
      setCookieDraft('');
      showToast({
        body: `${updated.display_name} cookie saved (${updated.status}).`,
        type: updated.status === 'expired' ? 'error' : 'info',
      });
    } catch {
      showToast({ body: 'Failed to save cookie.', type: 'error' });
    }
  };

  const handleDeleteCookie = async (platform: string, label: string) => {
    try {
      await deleteSessionMutation.mutateAsync(platform);
      showToast({ body: `Cleared stored cookie for ${label}.` });
    } catch {
      showToast({ body: `Failed to clear cookie for ${label}.`, type: 'error' });
    }
  };

  const handleRotateToken = async () => {
    try {
      await rotateTokenMutation.mutateAsync();
      setShowToken(true);
      showToast({ body: 'Sync token rotated. Update your Chrome extension with the new token.' });
    } catch {
      showToast({ body: 'Failed to rotate sync token.', type: 'error' });
    }
  };

  const rawToken = syncTokenQuery.data?.sync_token || '';
  const maskedToken = rawToken ? `${rawToken.slice(0, 12)}••••••••••••••••${rawToken.slice(-6)}` : '';

  return (
    <VStack gap={4}>
      <Card padding={5}>
        <VStack gap={4}>
          <HStack hAlign="between" vAlign="center" wrap="wrap" gap={3}>
            <VStack gap={1}>
              <HStack gap={2} vAlign="center">
                <Icon icon={ShieldCheckIcon} size="md" />
                <Heading level={2}>Cloud Cookie Vault &amp; Chrome Auto-Sync</Heading>
              </HStack>
              <Text size="sm" color="secondary">
                Cookies are stored encrypted in MongoDB so Render scrapers always use your latest browser sessions without restarts or redeploys.
              </Text>
            </VStack>

            <Button
              variant="primary"
              label={validatingPlatform === 'all' ? 'Validating All...' : 'Test All Sessions'}
              isLoading={validatingPlatform === 'all'}
              icon={<Icon icon={ArrowPathIcon} size="sm" />}
              onClick={handleValidateAll}
            />
          </HStack>

          <Divider />

          <VStack gap={3}>
            <HStack gap={2} vAlign="center">
              <Icon icon={KeyIcon} size="sm" />
              <Text size="sm" weight="semibold">
                Chrome Extension Sync Credentials
              </Text>
            </HStack>

            <Grid columns={{ minWidth: 280, max: 2 }} gap={4}>
              <VStack gap={2}>
                <Text size="xsm" color="secondary">
                  1. Sync Endpoint URL (paste into Chrome extension)
                </Text>
                <div className="flex items-center gap-2 w-full">
                  <div className="flex-1 min-w-0">
                    <TextInput
                      label="Sync Endpoint"
                      isLabelHidden
                      value={resolvedSyncEndpoint}
                      isReadOnly
                      width="100%"
                    />
                  </div>
                  <div className="shrink-0">
                    <Button
                      variant="secondary"
                      label="Copy"
                      icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
                      onClick={() => copyText(resolvedSyncEndpoint, 'Sync Endpoint URL')}
                    />
                  </div>
                </div>
              </VStack>

              <VStack gap={2}>
                <Text size="xsm" color="secondary">
                  2. Persistent Sync Token (never expires; rotate anytime)
                </Text>
                <div className="flex items-center gap-2 w-full">
                  <div className="flex-1 min-w-0">
                    <TextInput
                      label="Sync Token"
                      isLabelHidden
                      value={
                        syncTokenQuery.isLoading
                          ? 'Loading...'
                          : syncTokenQuery.isError
                            ? 'Failed to load token'
                            : showToken
                              ? rawToken
                              : maskedToken
                      }
                      isReadOnly
                      width="100%"
                    />
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      variant="secondary"
                      label={showToken ? 'Hide' : 'Show'}
                      isDisabled={!rawToken}
                      onClick={() => setShowToken((prev) => !prev)}
                    />
                    <Button
                      variant="secondary"
                      label="Copy"
                      isDisabled={!rawToken}
                      icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
                      onClick={() => copyText(rawToken, 'Sync Token')}
                    />
                    <Button
                      variant="secondary"
                      label="Rotate"
                      isLoading={rotateTokenMutation.isPending}
                      onClick={handleRotateToken}
                    />
                  </div>
                </div>
              </VStack>
            </Grid>

            <Text size="xsm" color="secondary">
              Load the <code className="px-1 py-0.5 rounded bg-white/10">chrome-extension/</code> folder in Chrome (<code className="px-1 py-0.5 rounded bg-white/10">chrome://extensions</code> → Developer mode → Load unpacked), paste the URL and token above, and any login or cookie update in Chrome syncs to Render automatically.
            </Text>
          </VStack>
        </VStack>
      </Card>

      {sessionsQuery.isLoading ? (
        <Grid columns={{ minWidth: 260, max: 2 }} gap={4}>
          {Array.from({ length: 6 }).map((_, idx) => (
            <Card key={idx} padding={4}>
              <VStack gap={3}>
                <Skeleton height={24} width="50%" index={idx} />
                <Skeleton height={16} width="80%" index={idx} />
                <Skeleton height={36} index={idx} />
              </VStack>
            </Card>
          ))}
        </Grid>
      ) : sessionsQuery.isError ? (
        <Card padding={4}>
          <HStack hAlign="between" vAlign="center" gap={3} wrap="wrap">
            <Text size="sm" className="text-red-400">
              Could not load platform sessions from the API. Click Retry or refresh.
            </Text>
            <Button
              variant="secondary"
              label="Retry"
              icon={<Icon icon={ArrowPathIcon} size="sm" />}
              onClick={() => {
                sessionsQuery.refetch();
                syncTokenQuery.refetch();
              }}
            />
          </HStack>
        </Card>
      ) : (
        <Grid columns={{ minWidth: 280, max: 2 }} gap={4}>
          {(sessionsQuery.data || []).map((session) => {
            const meta = getPlatformMeta(session.platform);
            const statusDisplay = getSessionStatusDisplay(session);
            const isEditing = editingPlatform === session.platform;
            const isValidatingThis = validatingPlatform === session.platform;

            return (
              <Card key={session.platform} padding={4}>
                <VStack gap={3}>
                  <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Badge variant={meta.badgeVariant} label={session.display_name} />
                      <StatusDot variant={statusDisplay.dot} label={statusDisplay.label} />
                      <Badge variant={statusDisplay.badge} label={statusDisplay.label} />
                    </HStack>
                    <Badge variant="neutral" label={`Source: ${session.source}`} />
                  </HStack>

                  <VStack gap={1}>
                    <Text size="xsm" color="secondary">
                      {session.has_cookie
                        ? `Stored (${session.cookie_length} chars): ${session.cookie_preview}`
                        : session.optional_cookie
                          ? 'No login cookie stored — guest pincode mode active.'
                          : 'No cookie stored yet — open site in Chrome with extension or paste manually.'}
                    </Text>
                    {session.updated_at && (
                      <Text size="xsm" color="secondary">
                        Updated: {formatDate(session.updated_at)}
                      </Text>
                    )}
                    {session.last_error && (
                      <Text size="xsm" className="text-red-400">
                        {session.last_error}
                      </Text>
                    )}
                  </VStack>

                  {isEditing && (
                    <VStack gap={2}>
                      <TextInput
                        label={`Paste ${session.display_name} Cookie Header`}
                        placeholder="session_id=...; ..."
                        value={cookieDraft}
                        onChange={setCookieDraft}
                        width="100%"
                      />
                      <HStack gap={2} hAlign="end">
                        <Button
                          variant="secondary"
                          label="Cancel"
                          onClick={() => {
                            setEditingPlatform(null);
                            setCookieDraft('');
                          }}
                        />
                        <Button
                          variant="primary"
                          label="Save &amp; Verify"
                          isLoading={updateSessionMutation.isPending}
                          onClick={() => handleSaveCookie(session.platform)}
                        />
                      </HStack>
                    </VStack>
                  )}

                  <HStack gap={2} wrap="wrap">
                    <Button
                      variant="secondary"
                      label={isValidatingThis ? 'Testing...' : 'Test'}
                      isLoading={isValidatingThis}
                      icon={<Icon icon={ArrowPathIcon} size="sm" />}
                      onClick={() => handleValidateOne(session.platform)}
                    />
                    <Button
                      variant="secondary"
                      label={isEditing ? 'Close' : 'Paste Cookie'}
                      onClick={() => {
                        if (isEditing) {
                          setEditingPlatform(null);
                          setCookieDraft('');
                        } else {
                          setEditingPlatform(session.platform);
                          setCookieDraft('');
                        }
                      }}
                    />
                    {session.has_cookie && (
                      <Button
                        variant="secondary"
                        label="Clear"
                        icon={<Icon icon={TrashIcon} size="sm" />}
                        onClick={() => handleDeleteCookie(session.platform, session.display_name)}
                      />
                    )}
                  </HStack>
                </VStack>
              </Card>
            );
          })}
        </Grid>
      )}
    </VStack>
  );
}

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
      <VStack gap={1}>
        <Heading level={2}>Scraper Preferences &amp; Categories</Heading>
        <Text size="sm" color="secondary">
          Choose which platforms and categories are monitored during scans
        </Text>
      </VStack>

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
          Manage cloud-synced session cookies, test live platform auth, and pick monitored categories
        </Text>
      </VStack>

      <SettingsNav />

      <CookieVaultSection />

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
