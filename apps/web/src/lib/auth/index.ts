export type { User, Session, AuthState } from "./types";
export { initialAuthState } from "./types";

export type { AuthClient, LoginCredentials } from "./auth-client";
export { authClient } from "./auth-client";

export { AuthProvider, useAuth } from "./auth-context";

export { AuthGuard } from "./auth-guard";

export { hasPermission, hasRole, canAccessWorkspace } from "./permissions";
