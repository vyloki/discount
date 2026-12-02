'use client';

import { ReactNode, useState } from 'react';
import NextLink from 'next/link';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Theme } from '@astryxdesign/core/theme';
import { LinkProvider } from '@astryxdesign/core/Link';
import { themes, defaultThemeSlug } from '../astryx-themes';
import { AuthProvider } from '@/providers/auth-provider';
import { ThemeProvider, useTheme } from '@/providers/theme-provider';

function AstryxProvider({ children }: { children: ReactNode }) {
  const { theme } = useTheme();

  return (
    <Theme theme={themes[defaultThemeSlug]} mode={theme}>
      <LinkProvider component={NextLink}>{children}</LinkProvider>
    </Theme>
  );
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60 * 1000,
            retry: 1,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AstryxProvider>
          <AuthProvider>{children}</AuthProvider>
        </AstryxProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
