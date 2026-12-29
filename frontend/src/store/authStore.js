import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { safeJsonStorage } from './safeStorage';

export const useAuthStore = create(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      activeCompany: null,
      companies: [],
      roles: [],
      permissions: [],
      isAuthenticated: false,

      setAuthSession: (payload) =>
        set({
          accessToken: payload.access_token,
          refreshToken: payload.refresh_token,
          user: payload.user,
          activeCompany: payload.active_company,
          companies: payload.companies || [],
          roles: payload.roles || [],
          permissions: payload.permissions || [],
          isAuthenticated: true,
        }),

      setMeContext: (payload) =>
        set({
          user: payload.user,
          activeCompany: payload.active_company,
          companies: payload.companies || [],
          roles: payload.roles || [],
          permissions: payload.permissions || [],
          isAuthenticated: true,
        }),

      setUser: (user) => set({ user }),

      setActiveCompany: (company) => set({ activeCompany: company }),

      clearAuth: () =>
        set({
          accessToken: null,
          refreshToken: null,
          user: null,
          activeCompany: null,
          companies: [],
          roles: [],
          permissions: [],
          isAuthenticated: false,
        }),

      hasPermission: (module, action = 'view') => {
        const { user, permissions } = get();
        if (!user) return false;
        if (user.is_super_admin) return true;
        return permissions.includes(`${module}:${action}`);
      },
    }),
    {
      name: 'erp-apsolutions-auth',
      storage: safeJsonStorage,
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        user: state.user,
        activeCompany: state.activeCompany,
        companies: state.companies,
        roles: state.roles,
        permissions: state.permissions,
        isAuthenticated: state.isAuthenticated,
      }),
    }
  )
);
