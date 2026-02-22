import { JWTPayload, User } from '@/types';

const TOKEN_KEY = 'northstar_auth_token';

/**
 * Parse JWT token payload (without verification - backend verifies)
 */
export function parseToken(token: string): JWTPayload | null {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    
    const payload = JSON.parse(atob(parts[1]));
    
    // Check expiration
    if (payload.exp && payload.exp < Math.floor(Date.now() / 1000)) {
      return null;
    }
    
    return {
      userId: payload.sub,
      email: payload.email,
      roles: payload.roles || [],
      exp: payload.exp,
    };
  } catch {
    return null;
  }
}

/**
 * Set auth token in localStorage
 */
export function setAuthToken(token: string): void {
  if (typeof window !== 'undefined') {
    localStorage.setItem(TOKEN_KEY, token);
  }
}

/**
 * Get auth token from localStorage
 */
export function getAuthToken(): string | null {
  if (typeof window !== 'undefined') {
    return localStorage.getItem(TOKEN_KEY);
  }
  return null;
}

/**
 * Remove auth token from localStorage
 */
export function removeAuthToken(): void {
  if (typeof window !== 'undefined') {
    localStorage.removeItem(TOKEN_KEY);
  }
}

/**
 * Get current user from token
 */
export function getCurrentUser(): User | null {
  const token = getAuthToken();
  if (!token) return null;
  
  const payload = parseToken(token);
  if (!payload) return null;
  
  return {
    id: payload.userId,
    email: payload.email,
    roles: payload.roles,
  };
}

/**
 * Check if user is authenticated
 */
export function isAuthenticated(): boolean {
  return getCurrentUser() !== null;
}

/**
 * Check if user has a specific role
 */
export function hasRole(role: string): boolean {
  const user = getCurrentUser();
  return user?.roles.includes(role) ?? false;
}

/**
 * Login user via backend API
 */
export async function loginUser(
  email: string,
  password: string,
  experience: string
): Promise<{ success: boolean; token?: string; user?: User; error?: string }> {
  try {
    const response = await fetch('/api/auth/login', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, password, experience }),
    });

    const data = await response.json();

    if (!data.success) {
      return { success: false, error: data.error || 'Login failed' };
    }

    const { token, user } = data.data;
    setAuthToken(token);

    return { success: true, token, user };
  } catch (error) {
    return { success: false, error: 'Network error during login' };
  }
}
