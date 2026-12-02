import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { mockApi } from '@/lib/mock-data';
import { UserSettings, PlatformSettings } from '@/types';

export function useUserSettings() {
  return useQuery({
    queryKey: ['settings'],
    queryFn: async () => {
      return mockApi.getUserSettings();
    },
  });
}

export function useUpdateSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: Partial<UserSettings>) => {
      return mockApi.updateUserSettings(data);
    },
    onSuccess: (data) => {
      queryClient.setQueryData(['settings'], data);
    },
  });
}

export function usePlatformSettings() {
  return useQuery({
    queryKey: ['platform-settings'],
    queryFn: async () => {
      return mockApi.getPlatformSettings();
    },
  });
}

export function useUpdatePlatformSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: PlatformSettings[]) => {
      return mockApi.updatePlatformSettings(data);
    },
    onSuccess: (data) => {
      queryClient.setQueryData(['platform-settings'], data);
    },
  });
}