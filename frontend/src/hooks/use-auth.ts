import { useMutation } from '@tanstack/react-query';
import api from '@/lib/api';

export function useLogin() {
  return useMutation({
    mutationFn: async (data: { email: string; password: string }) => {
      const response = await api.post('/auth/login', data);
      localStorage.setItem('token', response.data.access_token);
      return response.data;
    },
  });
}

export function useRegister() {
  return useMutation({
    mutationFn: async (data: { name: string; email: string; password: string }) => {
      const response = await api.post('/auth/register', data);
      localStorage.setItem('token', response.data.access_token);
      return response.data;
    },
  });
}

export function useCurrentUser() {
  return useMutation({
    mutationFn: async () => {
      const response = await api.get('/auth/me');
      return response.data;
    },
  });
}