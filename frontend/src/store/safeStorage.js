import { createJSONStorage } from 'zustand/middleware';

const memoryFallback = new Map();

const rawSafeStorage = {
  getItem: (name) => {
    try {
      if (typeof window !== 'undefined' && typeof window.localStorage?.getItem === 'function') {
        return window.localStorage.getItem(name);
      }
    } catch {
      // Fallback below
    }
    return memoryFallback.has(name) ? memoryFallback.get(name) : null;
  },
  setItem: (name, value) => {
    try {
      if (typeof window !== 'undefined' && typeof window.localStorage?.setItem === 'function') {
        window.localStorage.setItem(name, value);
        return;
      }
    } catch {
      // Fallback below
    }
    memoryFallback.set(name, value);
  },
  removeItem: (name) => {
    try {
      if (typeof window !== 'undefined' && typeof window.localStorage?.removeItem === 'function') {
        window.localStorage.removeItem(name);
        return;
      }
    } catch {
      // Fallback below
    }
    memoryFallback.delete(name);
  },
};

export const safeJsonStorage = createJSONStorage(() => rawSafeStorage);
