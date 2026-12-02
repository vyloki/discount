'use client';

import { Suspense } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { TabList, Tab } from '@astryxdesign/core/TabList';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import {
  AdjustmentsHorizontalIcon,
  BellIcon,
  MapPinIcon,
  Squares2X2Icon,
  UserCircleIcon,
  ClockIcon,
  ExclamationTriangleIcon,
} from '@heroicons/react/24/outline';

function SettingsNavInner() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const router = useRouter();

  const currentTab = pathname.startsWith('/settings/platforms')
    ? '/settings/platforms'
    : pathname.startsWith('/settings/profile')
      ? '/settings/profile'
      : pathname.startsWith('/settings/history')
        ? '/settings/history'
        : pathname.startsWith('/settings/errors')
          ? '/settings/errors'
          : searchParams.get('tab') === 'notifications'
            ? '/settings?tab=notifications'
            : searchParams.get('tab') === 'location'
              ? '/settings?tab=location'
              : '/settings';

  return (
    <TabList
      value={currentTab}
      onChange={(nextRoute) => router.push(nextRoute)}
      hasDivider
      aria-label="Settings sections"
    >
      <Tab
        value="/settings"
        label="General"
        href="/settings"
        icon={<Icon icon={AdjustmentsHorizontalIcon} size="sm" />}
      />
      <Tab
        value="/settings?tab=notifications"
        label="Notifications"
        href="/settings?tab=notifications"
        icon={<Icon icon={BellIcon} size="sm" />}
      />
      <Tab
        value="/settings?tab=location"
        label="Location"
        href="/settings?tab=location"
        icon={<Icon icon={MapPinIcon} size="sm" />}
      />
      <Tab
        value="/settings/platforms"
        label="Platforms"
        href="/settings/platforms"
        icon={<Icon icon={Squares2X2Icon} size="sm" />}
      />
      <Tab
        value="/settings/profile"
        label="Profile"
        href="/settings/profile"
        icon={<Icon icon={UserCircleIcon} size="sm" />}
      />
      <Tab
        value="/settings/history"
        label="History"
        href="/settings/history"
        icon={<Icon icon={ClockIcon} size="sm" />}
      />
      <Tab
        value="/settings/errors"
        label="Errors"
        href="/settings/errors"
        icon={<Icon icon={ExclamationTriangleIcon} size="sm" />}
      />
    </TabList>
  );
}

export function SettingsNav() {
  return (
    <Suspense fallback={<Skeleton height={36} width="100%" />}>
      <SettingsNavInner />
    </Suspense>
  );
}
