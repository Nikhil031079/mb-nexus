"use client";

import {
  createContext,
  useCallback,
  useContext,
  useState,
} from "react";
import type { AuthState } from "./types";
import { initialAuthState } from "./types";

interface AuthContextValue extends AuthState {
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: React.ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [state, setState] = useState<AuthState>({
    ...initialAuthState,
    isLoading: false,
  });

  const login = useCallback(async (_email: string, _password: string) => {
    void _email;
    void _password;
    setState((prev) => ({ ...prev, isLoading: true }));
    // Placeholder: no backend integration
    setState((prev) => ({
      ...prev,
      isLoading: false,
      user: null,
      session: null,
      isAuthenticated: false,
    }));
  }, []);

  const logout = useCallback(async () => {
    setState((prev) => ({ ...prev, isLoading: true }));
    setState({
      user: null,
      session: null,
      isAuthenticated: false,
      isLoading: false,
    });
  }, []);

  const refreshSession = useCallback(async () => {
    // Placeholder: no backend integration
  }, []);

  const value: AuthContextValue = {
    ...state,
    login,
    logout,
    refreshSession,
  };

  return (
    <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
