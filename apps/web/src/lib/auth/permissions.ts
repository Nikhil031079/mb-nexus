import type { User } from "./types";

export function hasPermission(user: User | null, permission: string): boolean {
  if (!user) return false;
  return user.permissions.includes(permission);
}

export function hasRole(user: User | null, role: string): boolean {
  if (!user) return false;
  return user.roles.includes(role);
}

export function canAccessWorkspace(
  user: User | null,
  workspaceId: string,
): boolean {
  if (!user) return false;
  return hasPermission(user, `workspace:${workspaceId}:access`);
}
