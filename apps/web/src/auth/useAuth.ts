import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api } from "../api/client";
import type { MfaChallenge, User } from "../api/types";

export const ME_KEY = ["auth", "me"] as const;

/** Current user, or null when not signed in. */
export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: async () => {
      try {
        return await api<User>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 60_000,
    retry: false,
  });
}

export const isChallenge = (r: User | MfaChallenge): r is MfaChallenge => "mfa_required" in r;

/** Password step; resolves to the user, or to a 2FA challenge (HTTP 202) when the account has 2FA on. */
export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<User | MfaChallenge>("/auth/login", { method: "POST", body }),
    onSuccess: (r) => {
      if (!isChallenge(r)) qc.setQueryData(ME_KEY, r);
    },
  });
}

/** Second step: a TOTP code from the authenticator app or a backup code. */
export function useLogin2fa() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { mfa_token: string; code: string }) => api<User>("/auth/login/2fa", { method: "POST", body }),
    onSuccess: (user) => qc.setQueryData(ME_KEY, user),
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSettled: () => {
      qc.clear();
      qc.setQueryData(ME_KEY, null);
    },
  });
}
