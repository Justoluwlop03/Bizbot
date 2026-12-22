"use client";

import useSWR from "swr";
import type { User } from "./types";

export type AuthStatus = { setup_required: boolean; user: User | null; csrf: string | null; business_name: string };

export function useAuth() {
  // Retry a few times: a free backend (Render) can take up to a minute to wake up.
  const { data, error, isLoading, isValidating, mutate } = useSWR<AuthStatus>("/api/auth/status", {
    revalidateOnFocus: false, shouldRetryOnError: true, errorRetryInterval: 5000, errorRetryCount: 8,
  });
  return { status: data, user: data?.user ?? null, isOwner: data?.user?.role === "owner", error, isLoading, isValidating, mutate };
}
