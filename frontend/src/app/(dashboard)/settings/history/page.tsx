'use client';

import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Badge } from '@astryxdesign/core/Badge';
import { StatusDot, StatusDotVariant } from '@astryxdesign/core/StatusDot';
import { Button } from '@astryxdesign/core/Button';
import { Table, TableColumn, proportional, pixel } from '@astryxdesign/core/Table';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Skeleton } from '@astryxdesign/core/Skeleton';
import { Icon } from '@astryxdesign/core/Icon';
import { ClockIcon, ArrowPathIcon } from '@heroicons/react/24/outline';
import { useScanHistory } from '@/hooks/use-deals';
import { formatDate } from '@/lib/utils';
import { getPlatformMeta } from '@/lib/platforms';
import { SettingsNav } from '@/components/settings/settings-nav';

interface ScanHistoryRow extends Record<string, unknown> {
  id: number;
  platform: string;
  scan_type?: string;
  deals_found: number;
  status: string;
  started_at: string;
  completed_at?: string | null;
}

function getStatusMeta(status: string): {
  dot: StatusDotVariant;
  badge: 'success' | 'error' | 'info' | 'warning';
  label: string;
} {
  const normalized = status.toLowerCase();
  if (normalized === 'completed' || normalized === 'success') {
    return { dot: 'success', badge: 'success', label: 'Completed' };
  }
  if (normalized === 'failed' || normalized === 'error') {
    return { dot: 'error', badge: 'error', label: 'Failed' };
  }
  if (normalized === 'running') {
    return { dot: 'accent', badge: 'info', label: 'Running' };
  }
  return { dot: 'warning', badge: 'warning', label: status || 'Pending' };
}

export default function SettingsHistoryPage() {
  const historyQuery = useScanHistory();
  const rows: ScanHistoryRow[] = Array.isArray(historyQuery.data)
    ? historyQuery.data
    : [];

  const columns: TableColumn<ScanHistoryRow>[] = [
    {
      key: 'platform',
      header: 'Platform',
      width: pixel(145),
      renderCell: (row) => {
        const meta = getPlatformMeta(row.platform);
        return <Badge variant={meta.badgeVariant} label={meta.label} />;
      },
    },
    {
      key: 'scan_type',
      header: 'Scan Type',
      width: pixel(110),
      renderCell: (row) => (
        <Badge variant="neutral" label={row.scan_type || 'scheduled'} />
      ),
    },
    {
      key: 'deals_found',
      header: 'Deals Found',
      align: 'end',
      width: pixel(105),
      renderCell: (row) => (
        <Text weight="semibold" hasTabularNumbers>
          {row.deals_found ?? 0}
        </Text>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      width: pixel(135),
      renderCell: (row) => {
        const meta = getStatusMeta(row.status);
        return (
          <HStack gap={2} vAlign="center">
            <StatusDot
              variant={meta.dot}
              label={meta.label}
              isPulsing={row.status.toLowerCase() === 'running'}
            />
            <Badge variant={meta.badge} label={meta.label} />
          </HStack>
        );
      },
    },
    {
      key: 'started_at',
      header: 'Started At',
      width: proportional(1, { minWidth: 140 }),
      renderCell: (row) => (
        <Text size="sm" color="secondary" hasTabularNumbers>
          {formatDate(row.started_at)}
        </Text>
      ),
    },
    {
      key: 'completed_at',
      header: 'Completed At',
      width: proportional(1, { minWidth: 140 }),
      renderCell: (row) => (
        <Text size="sm" color="secondary" hasTabularNumbers>
          {row.completed_at ? formatDate(row.completed_at) : 'In progress...'}
        </Text>
      ),
    },
  ];

  return (
    <VStack gap={6}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={4}>
        <VStack gap={1}>
          <Heading level={1}>Scan History</Heading>
          <Text color="secondary">
            Execution timeline of recent platform scraping runs and deal discoveries
          </Text>
        </VStack>

        <Button
          label="Refresh"
          variant="secondary"
          size="sm"
          isLoading={historyQuery.isFetching}
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          onClick={() => historyQuery.refetch()}
        />
      </HStack>

      <SettingsNav />

      <Card padding={4}>
        {historyQuery.isLoading ? (
          <VStack gap={3}>
            {Array.from({ length: 5 }).map((_, idx) => (
              <Skeleton key={idx} height={42} index={idx} />
            ))}
          </VStack>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<Icon icon={ClockIcon} size="lg" />}
            title="No scan runs recorded yet"
            description="Trigger a live deal scan from the Deals page to see platform execution history here."
            isCompact
          />
        ) : (
          <Table<ScanHistoryRow>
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
