'use client';

import { useState, FormEvent } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Button } from '@astryxdesign/core/Button';
import { Avatar } from '@astryxdesign/core/Avatar';
import { Badge } from '@astryxdesign/core/Badge';
import { Divider } from '@astryxdesign/core/Divider';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import { CheckIcon } from '@heroicons/react/24/outline';
import api from '@/lib/api';
import { formatDate } from '@/lib/utils';
import { useAuth } from '@/providers/auth-provider';
import { SettingsNav } from '@/components/settings/settings-nav';

interface ProfileResponse {
  id: number;
  name: string;
  email: string;
  created_at: string;
  is_active: boolean;
}

function ProfileForm({ profile }: { profile: ProfileResponse }) {
  const showToast = useToast();
  const queryClient = useQueryClient();
  const { updateUser } = useAuth();

  const [name, setName] = useState(profile.name || '');
  const [email, setEmail] = useState(profile.email || '');

  const saveMutation = useMutation({
    mutationFn: async () => {
      const response = await api.put('/auth/me', {
        name: name.trim(),
        email: email.trim(),
      });
      return response.data as ProfileResponse;
    },
    onSuccess: (updated) => {
      queryClient.setQueryData(['auth-me'], updated);
      updateUser({
        id: updated.id,
        name: updated.name,
        email: updated.email,
      });
      showToast({ body: 'Profile updated successfully!' });
    },
    onError: (err: unknown) => {
      const apiErr = err as { response?: { data?: { detail?: string } } };
      showToast({
        body: apiErr.response?.data?.detail || 'Failed to update profile.',
        type: 'error',
      });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  return (
    <Card padding={6}>
      <VStack gap={5}>
        <HStack gap={4} vAlign="center" wrap="wrap">
          <Avatar name={name || email} size="lg" tooltip={false} />
          <VStack gap={1}>
            <HStack gap={2} vAlign="center">
              <Heading level={2}>{profile.name}</Heading>
              <Badge
                variant={profile.is_active ? 'success' : 'neutral'}
                label={profile.is_active ? 'Active Account' : 'Inactive'}
              />
            </HStack>
            <Text size="sm" color="secondary">
              {profile.email}
            </Text>
            <Text size="xsm" color="secondary">
              Member since {formatDate(profile.created_at)}
            </Text>
          </VStack>
        </HStack>

        <Divider />

        <form onSubmit={handleSubmit}>
          <VStack gap={4}>
            <TextInput
              label="Full Name"
              value={name}
              onChange={setName}
              isRequired
              width="100%"
            />

            <TextInput
              label="Email Address"
              type="email"
              value={email}
              onChange={setEmail}
              isRequired
              width="100%"
            />

            <HStack hAlign="end">
              <Button
                type="submit"
                variant="primary"
                isLoading={saveMutation.isPending}
                label={saveMutation.isPending ? 'Saving...' : 'Save Profile'}
                icon={<Icon icon={CheckIcon} size="sm" />}
              />
            </HStack>
          </VStack>
        </form>
      </VStack>
    </Card>
  );
}

export default function ProfilePage() {
  const profileQuery = useQuery({
    queryKey: ['auth-me'],
    queryFn: async () => {
      const response = await api.get('/auth/me');
      return response.data as ProfileResponse;
    },
    staleTime: 60 * 1000,
  });

  return (
    <VStack gap={6} maxWidth={860}>
      <VStack gap={1}>
        <Heading level={1}>Profile</Heading>
        <Text color="secondary">
          Manage your DiscountHunter account identity and credentials
        </Text>
      </VStack>

      <SettingsNav />

      {profileQuery.isLoading ? (
        <Card padding={6}>
          <VStack gap={4}>
            <HStack gap={4} vAlign="center">
              <Skeleton width={48} height={48} radius="rounded" />
              <VStack gap={2}>
                <Skeleton width={160} height={22} />
                <Skeleton width={220} height={16} />
              </VStack>
            </HStack>
            <Skeleton height={44} />
            <Skeleton height={44} />
          </VStack>
        </Card>
      ) : profileQuery.isError || !profileQuery.data ? (
        <Card padding={6}>
          <EmptyState
            title="Unable to load profile"
            description="We could not retrieve your profile details."
            actions={
              <Button
                label="Retry"
                variant="primary"
                onClick={() => profileQuery.refetch()}
              />
            }
          />
        </Card>
      ) : (
        <ProfileForm key={profileQuery.data.id} profile={profileQuery.data} />
      )}
    </VStack>
  );
}
