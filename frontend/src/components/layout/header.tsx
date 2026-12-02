'use client';

import { useRouter } from 'next/navigation';
import { TopNav, TopNavHeading } from '@astryxdesign/core/TopNav';
import {
  SideNavCollapseButton,
  type SideNavControlledCollapsible,
} from '@astryxdesign/core/SideNav';
import { useAppShellMobile } from '@astryxdesign/core/AppShell';
import { NavIcon } from '@astryxdesign/core/NavIcon';
import { HStack } from '@astryxdesign/core/HStack';
import { Button } from '@astryxdesign/core/Button';
import { Avatar } from '@astryxdesign/core/Avatar';
import { Link } from '@astryxdesign/core/Link';
import { Text } from '@astryxdesign/core/Text';
import { Icon } from '@astryxdesign/core/Icon';
import { BellIcon, ShoppingBagIcon } from '@heroicons/react/24/outline';
import { ThemeToggle } from './theme-toggle';
import { useAuth } from '@/providers/auth-provider';

interface HeaderProps {
  sidebarCollapsible?: SideNavControlledCollapsible;
}

export function Header({ sidebarCollapsible }: HeaderProps) {
  const { user } = useAuth();
  const router = useRouter();
  const { isMobile } = useAppShellMobile();

  const brandHeading = (
    <TopNavHeading
      heading="DiscountHunter"
      headingHref="/deals"
      logo={<NavIcon icon={<Icon icon={ShoppingBagIcon} size="sm" />} />}
    />
  );

  return (
    <TopNav
      label="Dashboard header"
      heading={
        isMobile ? (
          brandHeading
        ) : sidebarCollapsible ? (
          <SideNavCollapseButton collapsible={sidebarCollapsible} size="md">
            <Icon icon="menu" color="inherit" />
          </SideNavCollapseButton>
        ) : undefined
      }
      centerContent={isMobile ? undefined : brandHeading}
      endContent={
        <HStack gap={2} vAlign="center">
          <ThemeToggle />
          <Button
            label="Scraper alerts"
            tooltip="View scraper health & alerts"
            variant="ghost"
            size="sm"
            isIconOnly
            icon={<Icon icon={BellIcon} />}
            onClick={() => router.push('/settings/errors')}
          />
          <Link href="/settings/profile">
            <HStack gap={2} vAlign="center">
              <Avatar
                name={user?.name || user?.email || 'User'}
                size="sm"
                tooltip={false}
              />
              <Text size="sm" weight="medium">
                {user?.name || 'Hunter'}
              </Text>
            </HStack>
          </Link>
        </HStack>
      }
    />
  );
}
