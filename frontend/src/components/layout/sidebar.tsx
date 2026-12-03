'use client';

import { usePathname } from 'next/navigation';
import {
  SideNav,
  SideNavSection,
  SideNavItem,
  type SideNavControlledCollapsible,
} from '@astryxdesign/core/SideNav';
import {
  TagIcon,
  MagnifyingGlassIcon,
  Cog6ToothIcon,
  ArrowRightStartOnRectangleIcon,
} from '@heroicons/react/24/outline';
import {
  TagIcon as TagIconSolid,
  MagnifyingGlassIcon as MagnifyingGlassIconSolid,
  Cog6ToothIcon as Cog6ToothIconSolid,
} from '@heroicons/react/24/solid';
import { useAuth } from '@/providers/auth-provider';

interface SidebarProps {
  collapsible?: SideNavControlledCollapsible;
}

export function Sidebar({ collapsible }: SidebarProps) {
  const pathname = usePathname();
  const normalizedPath = pathname.replace(/\/+$/, '') || '/';
  const { logout } = useAuth();

  return (
    <SideNav
      collapsible={collapsible ?? true}
      className={collapsible?.isCollapsed ? undefined : 'w-42'}
      footer={
        <SideNavSection title="Account" isHeaderHidden>
          <SideNavItem
            label="Log Out"
            icon={ArrowRightStartOnRectangleIcon}
            onClick={logout}
          />
        </SideNavSection>
      }
    >
      <SideNavSection title="Navigation" isHeaderHidden>
        <SideNavItem
          label="Deals"
          href="/deals"
          icon={TagIcon}
          selectedIcon={TagIconSolid}
          isSelected={normalizedPath === '/deals'}
        />
        <SideNavItem
          label="Price Compare"
          href="/search"
          icon={MagnifyingGlassIcon}
          selectedIcon={MagnifyingGlassIconSolid}
          isSelected={normalizedPath === '/search'}
        />
        <SideNavItem
          label="Settings"
          href="/settings"
          icon={Cog6ToothIcon}
          selectedIcon={Cog6ToothIconSolid}
          isSelected={
            normalizedPath === '/settings' || normalizedPath.startsWith('/settings/')
          }
        />
      </SideNavSection>
    </SideNav>
  );
}
