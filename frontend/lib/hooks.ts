"use client";

import { useQuery } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import type { Application, Approval, Opportunity, Profile, User } from "./types";

export const keys = {
  me: ["me"] as const,
  profile: ["profile"] as const,
  opportunities: ["opportunities"] as const,
  approvals: (s = "PENDING") => ["approvals", s] as const,
  applications: ["applications"] as const,
};

/** Only a real 401 means "not signed in". A sleeping or restarting server (502/503/504), a timeout or a dropped connection
 *  is retried with backoff, so a signed-in user is never sent to the login page because the API was slow to wake. */
export const isSignedOut = (e: unknown) => e instanceof ApiError && e.status === 401;
export const useMe = () =>
  useQuery({
    queryKey: keys.me,
    queryFn: () => api.get<User>("/auth/me"),
    retry: (count, err) => !isSignedOut(err) && !(err instanceof ApiError && err.status >= 400 && err.status < 500 && err.status !== 408 && err.status !== 429) && count < 6,
    retryDelay: (attempt) => Math.min(2000 * 2 ** attempt, 10_000),
    staleTime: 60_000,
  });
export const useProfile = () => useQuery({ queryKey: keys.profile, queryFn: () => api.get<Profile>("/profile") });
// Lists that the agent and the worker change in the background must refetch whenever they are opened,
// otherwise a page can show an empty cache while records already exist.
const live = { staleTime: 0, refetchOnMount: "always" as const };

export const useOpportunities = () => useQuery({ queryKey: keys.opportunities, queryFn: () => api.get<Opportunity[]>("/opportunities?limit=200"), ...live });
export const useApprovals = (status = "PENDING") =>
  useQuery({ queryKey: keys.approvals(status), queryFn: () => api.get<Approval[]>(`/approvals?status=${status}`), ...live, refetchInterval: status === "PENDING" ? 20_000 : false });
export const useApplications = () => useQuery({ queryKey: keys.applications, queryFn: () => api.get<{ applications: Application[]; statuses: string[] }>("/applications"), ...live });
