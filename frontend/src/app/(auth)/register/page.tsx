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
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import {
  ShoppingBagIcon,
  UserIcon,
  EnvelopeIcon,
  LockClosedIcon,
  ArrowRightIcon,
} from '@heroicons/react/24/outline';
import { useRegister } from '@/hooks/use-auth';
import { useAuth } from '@/providers/auth-provider';
import { ThemeToggle } from '@/components/layout/theme-toggle';

export default function RegisterPage() {
  const router = useRouter();
  const { login: authLogin } = useAuth();
  const registerMutation = useRegister();
  const showToast = useToast();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const passwordChecks = [
    { label: 'At least 6 characters', met: password.length >= 6 },
    { label: 'Contains a number', met: /\d/.test(password) },
    { label: 'Contains a letter', met: /[a-zA-Z]/.test(password) },
  ];

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (password.length < 6) {
      const message = 'Password must be at least 6 characters long.';
      setFormError(message);
      showToast({ body: message, type: 'error' });
      return;
    }
    try {
      const data = await registerMutation.mutateAsync({ name, email, password });
      await authLogin(data.access_token);
      showToast({ body: 'Account created! Welcome to DiscountHunter.' });
      router.push('/deals');
    } catch (err: unknown) {
      const apiErr = err as { response?: { data?: { detail?: string } } };
      const message = apiErr.response?.data?.detail || 'Registration failed. Please try again.';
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
                <Heading level={1}>Create Account</Heading>
                <Text color="secondary" size="sm" justify="center">
                  Start hunting 50%+ live deals across 6 Indian commerce platforms
                </Text>
              </VStack>

              <form onSubmit={handleSubmit}>
                <VStack gap={4}>
                  <TextInput
                    label="Full Name"
                    type="text"
                    autoComplete="name"
                    placeholder="Alex Hunter"
                    value={name}
                    onChange={setName}
                    isRequired
                    startIcon={<Icon icon={UserIcon} />}
                  />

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
                    autoComplete="new-password"
                    placeholder="Create a strong password"
                    value={password}
                    onChange={setPassword}
                    isRequired
                    startIcon={<Icon icon={LockClosedIcon} />}
                    status={formError ? { type: 'error', message: formError } : undefined}
                  />

                  <VStack gap={1}>
                    {passwordChecks.map((check) => (
                      <HStack key={check.label} gap={2} vAlign="center">
                        <StatusDot
                          variant={check.met ? 'success' : 'neutral'}
                          label={check.met ? `${check.label}: satisfied` : `${check.label}: pending`}
                        />
                        <Text
                          size="xsm"
                          color={check.met ? 'primary' : 'secondary'}
                        >
                          {check.label}
                        </Text>
                      </HStack>
                    ))}
                  </VStack>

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
                    isLoading={registerMutation.isPending}
                    label={registerMutation.isPending ? 'Creating account...' : 'Create Account'}
                    endContent={<Icon icon={ArrowRightIcon} size="sm" />}
                  />
                </VStack>
              </form>

              <Divider />

              <HStack gap={1} hAlign="center" vAlign="center">
                <Text size="sm" color="secondary">
                  Already have an account?
                </Text>
                <Link href="/login" size="sm">
                  Sign in
                </Link>
              </HStack>
            </VStack>
          </Card>
        </Center>
      }
    />
  );
}
