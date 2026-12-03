import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import api from '@/lib/api';
import { mockApi } from '@/lib/mock-data';
import {
  UserSettings,
  PlatformSettings,
  PlatformSessionInfo,
  SyncTokenInfo,
  SessionValidateResult,
} from '@/types';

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

export function usePlatformSessions() {
  return useQuery({
    queryKey: ['platform-sessions'],
    queryFn: async () => {
      const response = await api.get<PlatformSessionInfo[]>('/sessions');
      return response.data;
    },
    staleTime: 30 * 1000,
  });
}

export function useSyncToken() {
  return useQuery({
    queryKey: ['session-sync-token'],
    queryFn: async () => {
      const response = await api.get<SyncTokenInfo>('/sessions/sync-token');
      return response.data;
    },
    staleTime: 5 * 60 * 1000,
  });
}

export function useRotateSyncToken() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const response = await api.post<SyncTokenInfo>('/sessions/sync-token/rotate');
      return response.data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(['session-sync-token'], data);
    },
  });
}

export function useUpdatePlatformSession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({
      platform,
      cookie_header,
      validate_after_save = true,
    }: {
      platform: string;
      cookie_header: string;
      validate_after_save?: boolean;
    }) => {
      const response = await api.put<PlatformSessionInfo>(`/sessions/${platform}`, {
        cookie_header,
        validate_after_save,
      });
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['platform-sessions'] });
    },
  });
}

export function useDeletePlatformSession() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (platform: string) => {
      const response = await api.delete(`/sessions/${platform}`);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['platform-sessions'] });
    },
  });
}

export function useValidatePlatformSessions() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (platform?: string) => {
      if (platform) {
        const response = await api.post<SessionValidateResult>(`/sessions/${platform}/validate`);
        return [response.data];
      }
      const response = await api.post<{ results: SessionValidateResult[] }>('/sessions/validate');
      return response.data.results;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['platform-sessions'] });
    },
  });
}