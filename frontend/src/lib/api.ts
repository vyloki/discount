import axios from 'axios';

function resolveApiUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL?.trim();
  const isBrowser = typeof window !== 'undefined';
  const isLocalHost =
    isBrowser &&
    (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');

  if (configured) {
    const cleanConfigured = configured.replace(/\/+$/, '');
    const pointsToLocal =
      cleanConfigured.includes('localhost') || cleanConfigured.includes('127.0.0.1');
    if (!isBrowser || isLocalHost || !pointsToLocal) {
      return cleanConfigured;
    }
  }
  if (isBrowser) {
    if (window.location.port === '3000') {
      return 'http://localhost:8000/api';
    }
    return '/api';
  }
  return 'http://localhost:8000/api';
}

export const api = axios.create({
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use((config) => {
  if (!config.baseURL) {
    config.baseURL = resolveApiUrl();
  }
  const token = typeof window !== 'undefined' ? localStorage.getItem('token') : null;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      if (typeof window !== 'undefined') {
        const url = error.config?.url || '';
        const isAuthRequest = url.includes('/auth/login') || url.includes('/auth/register');
        const isAuthPage = window.location.pathname.startsWith('/login') || window.location.pathname.startsWith('/register');
        if (!isAuthRequest && !isAuthPage) {
          localStorage.removeItem('token');
          localStorage.removeItem('user');
          window.location.href = '/login';
        }
      }
    }
    return Promise.reject(error);
  }
);

export default api;