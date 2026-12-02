'use client';

import { useMemo } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Badge } from '@astryxdesign/core/Badge';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Button } from '@astryxdesign/core/Button';
import { Table, TableColumn, proportional, pixel } from '@astryxdesign/core/Table';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import { useToast } from '@astryxdesign/core/Toast';
import {
  ExclamationTriangleIcon,
  CheckCircleIcon,
  ClockIcon,
  ArrowPathIcon,
} from '@heroicons/react/24/outline';
import api from '@/lib/api';
import { useErrorLogs } from '@/hooks/use-deals';
import { formatDate } from '@/lib/utils';
import { getPlatformMeta } from '@/lib/platforms';
import { SettingsNav } from '@/components/settings/settings-nav';

interface ErrorLogRow extends Record<string, unknown> {
  id: number;
  platform: string;
  error_type: string;
  error_message: string;
  solution?: string | null;
  resolved: boolean;
  occurred_at: string;
}

export default function SettingsErrorsPage() {
  const showToast = useToast();
  const queryClient = useQueryClient();
  const errorsQuery = useErrorLogs();

  const rows: ErrorLogRow[] = useMemo(
    () => (Array.isArray(errorsQuery.data) ? errorsQuery.data : []),
    [errorsQuery.data]
  );

  const resolveMutation = useMutation({
    mutationFn: async (errorId: number) => {
      const response = await api.post(`/errors/${errorId}/resolve`);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['error-logs'] });
      showToast({ body: 'Issue marked as resolved.' });
    },
    onError: () => {
      showToast({ body: 'Failed to update issue status.', type: 'error' });
    },
  });

  const stats = useMemo(() => {
    const activeCount = rows.filter((r) => !r.resolved).length;
    const resolvedCount = rows.filter((r) => r.resolved).length;
    const pendingReviewCount = rows.filter((r) => !r.resolved && !r.solution).length;
    return { activeCount, resolvedCount, pendingReviewCount };
  }, [rows]);

  const columns: TableColumn<ErrorLogRow>[] = [
    {
      key: 'platform',
      header: 'Platform',
      width: pixel(140),
      renderCell: (row) => {
        const meta = getPlatformMeta(row.platform);
        return <Badge variant={meta.badgeVariant} label={meta.label} />;
      },
    },
    {
      key: 'error_type',
      header: 'Issue Type',
      width: pixel(125),
      renderCell: (row) => (
        <Text weight="semibold" size="sm">
          {row.error_type}
        </Text>
      ),
    },
    {
      key: 'error_message',
      header: 'Message',
      width: proportional(1, { minWidth: 135 }),
      renderCell: (row) => (
        <Text size="sm" color="secondary">
          {row.error_message}
        </Text>
      ),
    },
    {
      key: 'solution',
      header: 'Recommendation',
      width: proportional(1, { minWidth: 135 }),
      renderCell: (row) => (
        <Text size="sm">
          {row.solution || 'Review session cookie or retry scan.'}
        </Text>
      ),
    },
    {
      key: 'resolved',
      header: 'Status',
      width: pixel(102),
      renderCell: (row) => (
        <HStack gap={2} vAlign="center">
          <StatusDot
            variant={row.resolved ? 'success' : 'error'}
            label={row.resolved ? 'Resolved' : 'Active'}
          />
          <Badge
            variant={row.resolved ? 'success' : 'error'}
            label={row.resolved ? 'Resolved' : 'Active'}
          />
        </HStack>
      ),
    },
    {
      key: 'occurred_at',
      header: 'Occurred',
      width: pixel(120),
      renderCell: (row) => (
        <Text size="sm" color="secondary" hasTabularNumbers>
          {formatDate(row.occurred_at)}
        </Text>
      ),
    },
    {
      key: 'actions',
      header: 'Action',
      width: pixel(116),
      align: 'end',
      renderCell: (row) =>
        row.resolved ? (
          <Text size="xsm" color="secondary">
            Done
          </Text>
        ) : (
          <Button
            label="Resolve"
            variant="ghost"
            size="sm"
            isDisabled={resolveMutation.isPending}
            onClick={() => resolveMutation.mutate(row.id)}
          />
        ),
    },
  ];

  return (
    <VStack gap={6}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={4}>
        <VStack gap={1}>
          <Heading level={1}>Scraper Diagnostics</Heading>
          <Text color="secondary">
            Monitor session cookie expirations, rate limits, and platform scraper health
          </Text>
        </VStack>

        <Button
          label="Refresh"
          variant="secondary"
          size="sm"
          isLoading={errorsQuery.isFetching}
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          onClick={() => errorsQuery.refetch()}
        />
      </HStack>

      <SettingsNav />

      <Grid columns={{ minWidth: 200, max: 3 }} gap={4}>
        <Card padding={4} variant={stats.activeCount > 0 ? 'red' : 'default'}>
          <HStack hAlign="between" vAlign="center">
            <VStack gap={1}>
              <Text size="sm" color="secondary" weight="medium">
                Active Issues
              </Text>
              <Heading level={2}>{stats.activeCount}</Heading>
            </VStack>
            <Icon
              icon={ExclamationTriangleIcon}
              size="lg"
              color={stats.activeCount > 0 ? 'error' : 'secondary'}
            />
          </HStack>
        </Card>

        <Card padding={4} variant="green">
          <HStack hAlign="between" vAlign="center">
            <VStack gap={1}>
              <Text size="sm" color="secondary" weight="medium">
                Resolved
              </Text>
              <Heading level={2}>{stats.resolvedCount}</Heading>
            </VStack>
            <Icon icon={CheckCircleIcon} size="lg" color="success" />
          </HStack>
        </Card>

        <Card padding={4} variant={stats.pendingReviewCount > 0 ? 'yellow' : 'default'}>
          <HStack hAlign="between" vAlign="center">
            <VStack gap={1}>
              <Text size="sm" color="secondary" weight="medium">
                Pending Review
              </Text>
              <Heading level={2}>{stats.pendingReviewCount}</Heading>
            </VStack>
            <Icon
              icon={ClockIcon}
              size="lg"
              color={stats.pendingReviewCount > 0 ? 'warning' : 'secondary'}
            />
          </HStack>
        </Card>
      </Grid>

      <Card padding={4}>
        {errorsQuery.isLoading ? (
          <VStack gap={3}>
            {Array.from({ length: 5 }).map((_, idx) => (
              <Skeleton key={idx} height={42} index={idx} />
            ))}
          </VStack>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<Icon icon={CheckCircleIcon} size="lg" />}
            title="All scrapers healthy"
            description="No platform errors logged. All active cookie sessions and endpoints are operating normally."
            isCompact
          />
        ) : (
          <Table<ErrorLogRow>
            data={rows}
            columns={columns}
            idKey="id"
            dividers="rows"
            hasHover
          />
        )}
      </Card>
    </VStack>
  );
}
