'use client';

import { Suspense, useState, FormEvent } from 'react';
import { useSearchParams } from 'next/navigation';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Slider } from '@astryxdesign/core/Slider';
import { Switch } from '@astryxdesign/core/Switch';
import { Button } from '@astryxdesign/core/Button';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import { CheckIcon } from '@heroicons/react/24/outline';
import api from '@/lib/api';
import { useAuth } from '@/providers/auth-provider';
import { SettingsNav } from '@/components/settings/settings-nav';

interface ApiUserProfile {
  id: number;
  name: string;
  email: string;
  telegram_chat_id?: string | null;
  discount_threshold: number;
  location_pincode?: string | null;
  location_lat?: number | null;
  location_lng?: number | null;
}

function SettingsForm({
  initialUser,
  activeTab,
}: {
  initialUser: ApiUserProfile;
  activeTab: 'general' | 'notifications' | 'location';
}) {
  const showToast = useToast();
  const queryClient = useQueryClient();
  const { updateUser } = useAuth();

  const [name, setName] = useState(initialUser.name || '');
  const [email, setEmail] = useState(initialUser.email || '');
  const [discountThreshold, setDiscountThreshold] = useState(
    initialUser.discount_threshold ?? 50
  );
  const [notificationsEnabled, setNotificationsEnabled] = useState(
    Boolean(initialUser.telegram_chat_id)
  );
  const [telegramChatId, setTelegramChatId] = useState(
    initialUser.telegram_chat_id || ''
  );
  const [pincode, setPincode] = useState(initialUser.location_pincode || '');
  const [lat, setLat] = useState(
    initialUser.location_lat != null ? String(initialUser.location_lat) : ''
  );
  const [lng, setLng] = useState(
    initialUser.location_lng != null ? String(initialUser.location_lng) : ''
  );

  const saveMutation = useMutation({
    mutationFn: async () => {
      const parsedLat = lat.trim() ? Number(lat.trim()) : null;
      const parsedLng = lng.trim() ? Number(lng.trim()) : null;
      const payload = {
        name: name.trim(),
        email: email.trim(),
        discount_threshold: discountThreshold,
        telegram_chat_id: notificationsEnabled
          ? telegramChatId.trim() || null
          : null,
        location_pincode: pincode.trim() || null,
        location_lat: Number.isFinite(parsedLat) ? parsedLat : null,
        location_lng: Number.isFinite(parsedLng) ? parsedLng : null,
      };
      const response = await api.put('/auth/me', payload);
      return response.data as ApiUserProfile;
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(['auth-me'], updated);
      updateUser({
        id: updated.id,
        name: updated.name,
        email: updated.email,
        telegram_chat_id: updated.telegram_chat_id ?? undefined,
      });
      showToast({ body: 'Settings saved successfully!' });
    },
    onError: (err: unknown) => {
      const apiErr = err as { response?: { data?: { detail?: string } } };
      showToast({
        body: apiErr.response?.data?.detail || 'Failed to save settings.',
        type: 'error',
      });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  return (
    <form onSubmit={handleSubmit}>
      <VStack gap={5}>
        {activeTab === 'general' && (
          <Card padding={5}>
            <VStack gap={5}>
              <VStack gap={1}>
                <Heading level={2}>Deal Threshold &amp; Account</Heading>
                <Text size="sm" color="secondary">
                  Choose the minimum discount percentage tracked across scrapers and alerts.
                </Text>
              </VStack>

              <Slider
                label="Minimum Discount Alert Threshold"
                description="Only highlight and notify on deals at or above this discount percentage."
                min={0}
                max={90}
                step={5}
                value={discountThreshold}
                valueDisplay="text"
                formatValue={(v) => `${v}%`}
                width="100%"
                onChange={setDiscountThreshold}
              />

              <TextInput
                label="Display Name"
                value={name}
                onChange={setName}
                isRequired
                width="100%"
              />

              <TextInput
                label="Account Email"
                type="email"
                value={email}
                onChange={setEmail}
                isRequired
                width="100%"
              />
            </VStack>
          </Card>
        )}

        {activeTab === 'notifications' && (
          <Card padding={5}>
            <VStack gap={5}>
              <VStack gap={1}>
                <Heading level={2}>Telegram Deal Alerts</Heading>
                <Text size="sm" color="secondary">
                  Receive instant messages whenever high-discount drops match your threshold.
                </Text>
              </VStack>

              <Switch
                label="Enable Telegram notifications"
                description="Turn on instant bot delivery for matching deals."
                value={notificationsEnabled}
                onChange={setNotificationsEnabled}
              />

              <TextInput
                label="Telegram Chat ID"
                description="Message @userinfobot on Telegram to find your numeric Chat ID."
                placeholder="e.g. 123456789"
                value={telegramChatId}
                onChange={setTelegramChatId}
                isDisabled={!notificationsEnabled}
                disabledMessage="Enable Telegram notifications above to configure a Chat ID."
                width="100%"
              />
            </VStack>
          </Card>
        )}

        {activeTab === 'location' && (
          <Card padding={5}>
            <VStack gap={5}>
              <VStack gap={1}>
                <Heading level={2}>Delivery Store Location</Heading>
                <Text size="sm" color="secondary">
                  Configure your target pincode and coordinates for dark-store inventory and pricing accuracy.
                </Text>
              </VStack>

              <TextInput
                label="Delivery Pincode"
                placeholder="e.g. 500081"
                value={pincode}
                onChange={setPincode}
                width="100%"
              />

              <HStack gap={4} wrap="wrap">
                <TextInput
                  label="Latitude"
                  placeholder="e.g. 17.4435"
                  value={lat}
                  onChange={setLat}
                  width={220}
                />
                <TextInput
                  label="Longitude"
                  placeholder="e.g. 78.3772"
                  value={lng}
                  onChange={setLng}
                  width={220}
                />
              </HStack>
            </VStack>
          </Card>
        )}

        <HStack hAlign="end">
          <Button
            type="submit"
            variant="primary"
            isLoading={saveMutation.isPending}
            label={saveMutation.isPending ? 'Saving...' : 'Save Settings'}
            icon={<Icon icon={CheckIcon} size="sm" />}
          />
        </HStack>
      </VStack>
    </form>
  );
}

function SettingsContent() {
  const searchParams = useSearchParams();
  const tabParam = searchParams.get('tab');
  const activeTab: 'general' | 'notifications' | 'location' =
    tabParam === 'notifications'
      ? 'notifications'
      : tabParam === 'location'
        ? 'location'
        : 'general';

  const userQuery = useQuery({
    queryKey: ['auth-me'],
    queryFn: async () => {
      const response = await api.get('/auth/me');
      return response.data as ApiUserProfile;
    },
    staleTime: 60 * 1000,
  });

  return (
    <VStack gap={6} maxWidth={860}>
      <VStack gap={1}>
        <Heading level={1}>Settings</Heading>
        <Text color="secondary">
          Manage your discount alerts, delivery location, platforms, profile, history, and diagnostics
        </Text>
      </VStack>

      <SettingsNav />

      {userQuery.isLoading ? (
        <Card padding={5}>
          <VStack gap={4}>
            <Skeleton height={32} width="50%" />
            <Skeleton height={48} />
            <Skeleton height={48} />
            <Skeleton height={48} />
          </VStack>
        </Card>
      ) : userQuery.isError || !userQuery.data ? (
        <Card padding={6}>
          <EmptyState
            title="Unable to load settings"
            description="Could not fetch your account preferences from the server."
            actions={
              <Button
                label="Retry"
                variant="primary"
                onClick={() => userQuery.refetch()}
              />
            }
          />
        </Card>
      ) : (
        <SettingsForm
          key={userQuery.data.id}
          initialUser={userQuery.data}
          activeTab={activeTab}
        />
      )}
    </VStack>
  );
}

export default function SettingsPage() {
  return (
    <Suspense
      fallback={
        <VStack gap={4} maxWidth={860}>
          <Skeleton height={40} width={200} />
          <Skeleton height={320} />
        </VStack>
      }
    >
      <SettingsContent />
    </Suspense>
  );
}
