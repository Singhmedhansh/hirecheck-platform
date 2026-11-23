"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { Application, Approval, Opportunity, Profile, User } from "./types";

export const keys = {
  me: ["me"] as const,
  profile: ["profile"] as const,
  opportunities: ["opportunities"] as const,
  approvals: (s = "PENDING") => ["approvals", s] as const,
  applications: ["applications"] as const,
};

export const useMe = () => useQuery({ queryKey: keys.me, queryFn: () => api.get<User>("/auth/me"), retry: false, staleTime: 60_000 });
export const useProfile = () => useQuery({ queryKey: keys.profile, queryFn: () => api.get<Profile>("/profile") });
// Lists that the agent and the worker change in the background must refetch whenever they are opened,
// otherwise a page can show an empty cache while records already exist.
const live = { staleTime: 0, refetchOnMount: "always" as const };

export const useOpportunities = () => useQuery({ queryKey: keys.opportunities, queryFn: () => api.get<Opportunity[]>("/opportunities?limit=200"), ...live });
export const useApprovals = (status = "PENDING") =>
  useQuery({ queryKey: keys.approvals(status), queryFn: () => api.get<Approval[]>(`/approvals?status=${status}`), ...live, refetchInterval: status === "PENDING" ? 20_000 : false });
export const useApplications = () => useQuery({ queryKey: keys.applications, queryFn: () => api.get<{ applications: Application[]; statuses: string[] }>("/applications"), ...live });
