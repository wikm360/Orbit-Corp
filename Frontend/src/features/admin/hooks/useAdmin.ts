import { useCallback, useEffect, useState } from "react";
import { friendlyErrorMessage } from "@/shared/lib/errorMessages";
import { Team, TeamMembership, User, UserRole } from "@/shared/types";
import { adminApi } from "../api/adminApi";

export function useAdmin() {
  const [users, setUsers] = useState<User[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [memberships, setMemberships] = useState<Record<string, TeamMembership[]>>({});
  const [isLoading, setIsLoading] = useState(true);
  const [isMutating, setIsMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /** `silent` refreshes the data in place (after a mutation) without swapping the page for the loading state. */
  const refresh = useCallback(async (silent = false) => {
    if (!silent) setIsLoading(true);
    try {
      const [usersData, teamsData] = await Promise.all([adminApi.listUsers(), adminApi.listTeams()]);
      const memberLists = await Promise.all(teamsData.map((team) => adminApi.teamMembers(team.id)));
      setUsers(usersData);
      setTeams(teamsData);
      setMemberships(Object.fromEntries(teamsData.map((team, index) => [team.id, memberLists[index] ?? []])));
      setError(null);
    } catch (err) {
      setError(friendlyErrorMessage(err, "دریافت اطلاعات پنل مدیریت ناموفق بود."));
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void refresh(), 0);
    return () => window.clearTimeout(timer);
  }, [refresh]);

  const mutate = useCallback(async <T,>(action: () => Promise<T>): Promise<T> => {
    setIsMutating(true);
    setError(null);
    try {
      const result = await action();
      await refresh(true);
      return result;
    } catch (err) {
      setError(friendlyErrorMessage(err, "عملیات ناموفق بود."));
      throw err;
    } finally {
      setIsMutating(false);
    }
  }, [refresh]);

  return {
    users, teams, memberships, isLoading, isMutating, error, refresh,
    createTeam: (name: string, description?: string) => mutate(() => adminApi.createTeam(name, description)),
    assignUserToTeam: (userId: string, teamId: string, role: "leader" | "member") => mutate(() => adminApi.assignUserToTeam(teamId, userId, role)),
    removeUserFromTeam: (userId: string, teamId: string) => mutate(() => adminApi.removeUserFromTeam(teamId, userId)),
    setUserRole: (userId: string, role: UserRole) => mutate(() => adminApi.setUserRole(userId, role)),
    applyPreset: (presetId: string, userIds: string[], mode: "add" | "replace") => mutate(() => adminApi.applyPreset(presetId, userIds, mode)),
    bulkCapability: (key: string, userIds: string[], enabled: boolean) => mutate(() => adminApi.bulkCapability(key, userIds, enabled)),
    setCapability: (userId: string, key: string, enabled: boolean) => mutate(() => adminApi.setUserCapability(userId, key, enabled)),
    setTokenLimit: (userId: string, limit: number | null) => mutate(() => adminApi.setTokenLimit(userId, limit)),
    extendTokenLimit: (userId: string, add: number) => mutate(() => adminApi.extendTokenLimit(userId, add)),
    resetTokenUsage: (userId: string) => mutate(() => adminApi.resetTokenUsage(userId)),
  };
}
