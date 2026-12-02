export interface User {
  id: number;
  email: string;
  name: string;
  created_at: string;
}

export interface LoginData {
  email: string;
  password: string;
}

export interface RegisterData {
  email: string;
  password: string;
  name: string;
}

export const authApi = {
  async login(data: LoginData) {
    const token = btoa(JSON.stringify({ email: data.email, exp: Date.now() + 86400000 }));
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify({ id: 1, email: data.email, name: 'Demo User', created_at: new Date().toISOString() }));
    return { access_token: token };
  },

  async register(data: RegisterData) {
    const token = btoa(JSON.stringify({ email: data.email, exp: Date.now() + 86400000 }));
    localStorage.setItem('token', token);
    localStorage.setItem('user', JSON.stringify({ id: 1, email: data.email, name: data.name, created_at: new Date().toISOString() }));
    return { access_token: token };
  },

  logout() {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    window.location.href = '/login';
  },

  async getCurrentUser() {
    const userStr = localStorage.getItem('user');
    if (userStr) return JSON.parse(userStr);
    return { id: 1, email: 'demo@discounthunter.com', name: 'Demo User', created_at: new Date().toISOString() };
  },

  async updateProfile(data: Partial<User>) {
    const userStr = localStorage.getItem('user');
    if (userStr) {
      const user = JSON.parse(userStr);
      const updated = { ...user, ...data };
      localStorage.setItem('user', JSON.stringify(updated));
      return updated;
    }
    return data;
  },
};

export function getToken(): string | null {
  return typeof window !== 'undefined' ? localStorage.getItem('token') : null;
}

export function isAuthenticated(): boolean {
  return !!getToken();
}