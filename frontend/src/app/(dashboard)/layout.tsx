'use client';

import { ReactNode, useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { useRouter } from 'next/navigation';
import { AppShell } from '@astryxdesign/core/AppShell';
import { Layout } from '@astryxdesign/core/Layout';
import { Center } from '@astryxdesign/core/Center';
import { Spinner } from '@astryxdesign/core/Spinner';
import type { SideNavControlledCollapsible } from '@astryxdesign/core/SideNav';
import { isAuthenticated } from '@/lib/auth';
import { Sidebar } from '@/components/layout/sidebar';
import { Header } from '@/components/layout/header';

const emptySubscribe = () => () => {};

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const isMounted = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false
  );

  const sidebarCollapsible = useMemo<SideNavControlledCollapsible>(
    () => ({
      isCollapsed: isSidebarCollapsed,
      onCollapsedChange: setIsSidebarCollapsed,
      hasButton: false,
    }),
    [isSidebarCollapsed]
  );

  useEffect(() => {
    if (isMounted && !isAuthenticated()) {
      router.replace('/login');
    }
  }, [isMounted, router]);

  if (!isMounted || !isAuthenticated()) {
    return (
      <Layout
        height="fill"
        content={
          <Center axis="both">
            <Spinner size="lg" label="Loading workspace" />
          </Center>
        }
      />
    );
  }

  return (
    <AppShell
      height="fill"
      variant="elevated"
      contentPadding={6}
      sideNav={<Sidebar collapsible={sidebarCollapsible} />}
      topNav={<Header sidebarCollapsible={sidebarCollapsible} />}
    >
      {children}
    </AppShell>
  );
}
