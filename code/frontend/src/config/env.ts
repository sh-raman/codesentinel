/**
 * Centralized environment configuration for CodeSentinel AI frontend.
 * All API URLs and mock/real mode toggles must be read from here.
 */
const metaEnv = import.meta.env as
  | { VITE_API_BASE_URL?: string; VITE_USE_MOCK_API?: string }
  | undefined;

export const env = {
  apiBaseUrl: metaEnv?.VITE_API_BASE_URL || 'http://localhost:8000',
  useMockApi: metaEnv?.VITE_USE_MOCK_API !== 'false',
} as const;
