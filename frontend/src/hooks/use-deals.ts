import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import api from '@/lib/api';

interface DealsParams {
  platform?: string;
  category?: string;
  min_discount?: number;
  max_discount?: number;
  max_price?: number;
  search?: string;
  sort?: 'discount_desc' | 'price_asc' | 'recent';
  page?: number;
  limit?: number;
}

export function useDeals(params: DealsParams = {}) {
  const { page = 1, limit = 20, ...rest } = params;

  return useQuery({
    queryKey: ['deals', params],
    queryFn: async () => {
      const response = await api.get('/deals/', {
        params: {
          page,
          per_page: limit,
          ...rest,
        },
      });
      return response.data;
    },
    refetchInterval: 30000, // Refresh every 30 seconds for live data
  });
}

export interface TriggerScanParams {
  platform?: string;
  threshold?: number;
  max_discount?: number;
}

export function useTriggerScan() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (params?: string | TriggerScanParams) => {
      const config: TriggerScanParams =
        typeof params === 'string' ? { platform: params } : (params ?? {});
      const queryParams: Record<string, number> = {};
      if (config.threshold !== undefined) {
        queryParams.threshold = config.threshold;
      }
      if (config.max_discount !== undefined) {
        queryParams.max_discount = config.max_discount;
      }
      const endpoint = config.platform
        ? `/scrape/${config.platform}`
        : '/scrape/all';
      const response = await api.post(endpoint, null, {
        params: Object.keys(queryParams).length > 0 ? queryParams : undefined,
      });
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['deals'] });
      queryClient.invalidateQueries({ queryKey: ['deal-categories'] });
      queryClient.invalidateQueries({ queryKey: ['scan-history'] });
    },
  });
}

export function useScanHistory() {
  return useQuery({
    queryKey: ['scan-history'],
    queryFn: async () => {
      const response = await api.get('/history/');
      return response.data;
    },
    refetchInterval: 30000,
  });
}

export function useErrorLogs() {
  return useQuery({
    queryKey: ['error-logs'],
    queryFn: async () => {
      const response = await api.get('/errors/');
      return response.data;
    },
  });
}

export function useToggleFavorite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (dealId: number) => {
      const response = await api.post(`/deals/toggle-favorite/${dealId}`);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['deals'] });
    },
  });
}

export function useDealCategories(params?: {
  min_discount?: number;
  max_discount?: number;
  platform?: string;
  search?: string;
}) {
  return useQuery({
    queryKey: ['deal-categories', params],
    queryFn: async () => {
      const response = await api.get('/deals/categories', { params });
      return response.data;
    },
    refetchInterval: 60000,
  });
}

export function useProductSearch() {
  const [isSearching, setIsSearching] = useState(false);

  const searchQuery = useMutation({
    mutationFn: async (query: string) => {
      setIsSearching(true);
      try {
        const response = await api.get('/search/', { params: { q: query } });
        return response.data;
      } finally {
        setIsSearching(false);
      }
    },
  });

  return {
    ...searchQuery,
    isSearching,
  };
}