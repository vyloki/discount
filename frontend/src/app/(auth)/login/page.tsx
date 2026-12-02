'use client';

import { useState, FormEvent } from 'react';
import { useRouter } from 'next/navigation';
import { Layout } from '@astryxdesign/core/Layout';
import { TopNav } from '@astryxdesign/core/TopNav';
import { Center } from '@astryxdesign/core/Center';
import { Card } from '@astryxdesign/core/Card';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { Button } from '@astryxdesign/core/Button';
import { Link } from '@astryxdesign/core/Link';
import { Divider } from '@astryxdesign/core/Divider';
import { NavIcon } from '@astryxdesign/core/NavIcon';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import {
  ShoppingBagIcon,
  EnvelopeIcon,
  LockClosedIcon,
  ArrowRightIcon,
} from '@heroicons/react/24/outline';
import { useLogin } from '@/hooks/use-auth';
import { useAuth } from '@/providers/auth-provider';
import { ThemeToggle } from '@/components/layout/theme-toggle';

export default function LoginPage() {
  const router = useRouter();
  const { login: authLogin } = useAuth();
  const loginMutation = useLogin();
  const showToast = useToast();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    try {
      const data = await loginMutation.mutateAsync({ email, password });
      await authLogin(data.access_token);
      showToast({ body: 'Welcome back to DiscountHunter!' });
      router.push('/deals');
    } catch (err: unknown) {
      const apiErr = err as { response?: { data?: { detail?: string } } };
      const message =
        apiErr.response?.data?.detail || 'Login failed. Please check your credentials.';
      setFormError(message);
      showToast({ body: message, type: 'error' });
    }
  };

  return (
    <Layout
      height="fill"
      padding={4}
      header={<TopNav label="Authentication navigation" endContent={<ThemeToggle />} />}
      content={
        <Center axis="both">
          <Card width="100%" maxWidth={420} padding={6} elevation="med">
            <VStack gap={5}>
              <VStack gap={2} hAlign="center">
                <NavIcon icon={<Icon icon={ShoppingBagIcon} size="md" />} />
                <Heading level={1}>DiscountHunter</Heading>
                <Text color="secondary" size="sm" justify="center">
                  Sign in to track 50%+ live deals across grocery and quick-commerce apps
                </Text>
              </VStack>

              <form onSubmit={handleSubmit}>
                <VStack gap={4}>
                  <TextInput
                    label="Email"
                    type="email"
                    autoComplete="email"
                    placeholder="you@example.com"
                    value={email}
                    onChange={setEmail}
                    isRequired
                    startIcon={<Icon icon={EnvelopeIcon} />}
                  />

                  <TextInput
                    label="Password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    placeholder="Enter your password"
                    value={password}
                    onChange={setPassword}
                    isRequired
                    startIcon={<Icon icon={LockClosedIcon} />}
                    status={formError ? { type: 'error', message: formError } : undefined}
                  />

                  <CheckboxInput
                    label="Show password"
                    size="sm"
                    value={showPassword}
                    onChange={setShowPassword}
                  />

                  <Button
                    type="submit"
                    variant="primary"
                    width="100%"
                    isLoading={loginMutation.isPending}
                    label={loginMutation.isPending ? 'Signing in...' : 'Sign In'}
                    endContent={<Icon icon={ArrowRightIcon} size="sm" />}
                  />
                </VStack>
              </form>

              <Divider />

              <HStack gap={1} hAlign="center" vAlign="center">
                <Text size="sm" color="secondary">
                  Don&apos;t have an account?
                </Text>
                <Link href="/register" size="sm">
                  Create one
                </Link>
              </HStack>
            </VStack>
          </Card>
        </Center>
      }
    />
  );
}
