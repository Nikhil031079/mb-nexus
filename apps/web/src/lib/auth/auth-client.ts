import type { User, Session } from "./types";

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface AuthClient {
  login(credentials: LoginCredentials): Promise<{ user: User; session: Session }>;
  logout(): Promise<void>;
  getSession(): Promise<Session | null>;
  refreshSession(): Promise<Session | null>;
}

export const authClient: AuthClient = {
  async login(credentials: LoginCredentials) {
    void credentials;
    throw new Error("Auth client not configured. Implement backend authentication.");
  },

  async logout() {
    throw new Error("Auth client not configured. Implement backend authentication.");
  },

  async getSession() {
    return null;
  },

  async refreshSession() {
    return null;
  },
};
