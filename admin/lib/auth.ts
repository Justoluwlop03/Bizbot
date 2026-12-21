"use client";

import useSWR from "swr";
import type { User } from "./types";

export type AuthStatus = { setup_required: boolean; user: User | null; csrf: string | null; business_name: string };

export function useAuth() {
  const { data, error, isLoading, mutate } = useSWR<AuthStatus>("/api/auth/status", { revalidateOnFocus: false });
  return { status: data, user: data?.user ?? null, isOwner: data?.user?.role === "owner", error, isLoading, mutate };
}
