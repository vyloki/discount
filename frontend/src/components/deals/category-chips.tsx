'use client';

import { TabList, Tab } from '@astryxdesign/core/TabList';
import { Badge } from '@astryxdesign/core/Badge';
import { Icon } from '@astryxdesign/core/Icon';
import { TagIcon } from '@heroicons/react/24/outline';

export interface CategoryItem {
  name: string;
  count: number;
}

interface CategoryChipsProps {
  categories: CategoryItem[];
  selected: string | null;
  onSelect: (category: string | null) => void;
  totalCount: number;
}

const ALL_VALUE = '__all__';

export function CategoryChips({
  categories,
  selected,
  onSelect,
  totalCount,
}: CategoryChipsProps) {
  return (
    <TabList
      value={selected ?? ALL_VALUE}
      onChange={(val) => onSelect(val === ALL_VALUE ? null : val)}
      hasDivider
      aria-label="Deal categories"
    >
      <Tab
        value={ALL_VALUE}
        label="All"
        icon={<Icon icon={TagIcon} size="sm" />}
        endContent={
          <Badge
            label={totalCount}
            variant={selected === null ? 'info' : 'neutral'}
          />
        }
      />
      {categories.map((cat) => (
        <Tab
          key={cat.name}
          value={cat.name}
          label={cat.name}
          endContent={
            <Badge
              label={cat.count}
              variant={selected === cat.name ? 'info' : 'neutral'}
            />
          }
        />
      ))}
    </TabList>
  );
}
