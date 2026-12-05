import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { withShrunkPhotos } from "../lib/shrinkPhotos";
import { api } from "./client";
import type { Paginated, ReportDetail, ReportListItem, ReportStatus } from "./types";

export interface ReportFilters {
  bbox?: string; // min_lng,min_lat,max_lng,max_lat
  near?: string; // lat,lng
  radius_km?: number;
  status?: string;
  urgency?: string;
}

export function useReports(filters: ReportFilters, enabled = true) {
  return useQuery({
    queryKey: ["reports", filters],
    queryFn: async () => (await api.get<Paginated<ReportListItem>>("/reports/", { params: filters })).data,
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useMyReports() {
  return useQuery({
    queryKey: ["reports", "mine"],
    queryFn: async () => (await api.get<Paginated<ReportListItem>>("/reports/mine/")).data,
  });
}

export function useAssignedReports() {
  return useQuery({
    queryKey: ["reports", "assigned"],
    queryFn: async () => (await api.get<Paginated<ReportListItem>>("/reports/assigned/")).data,
  });
}

/** Admins: reports whose rescue photo is waiting to be checked. */
export function useRescueReviews(enabled = true) {
  return useQuery({
    queryKey: ["reports", "rescue-reviews"],
    queryFn: async () => (await api.get<Paginated<ReportDetail>>("/reports/rescue-reviews/")).data,
    enabled,
    refetchInterval: 60_000,
  });
}

export function useReport(id: string | undefined) {
  return useQuery({
    queryKey: ["report", id],
    queryFn: async () => (await api.get<ReportDetail>(`/reports/${id}/`)).data,
    enabled: !!id,
  });
}

export function useCreateReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (form: FormData) => (await api.post<ReportDetail>("/reports/", await withShrunkPhotos(form))).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports"] }),
  });
}

/** Claim, unclaim, status change and posting updates all return/refresh the report. */
export function useReportActions(id: string) {
  const qc = useQueryClient();
  const done = (report?: ReportDetail) => {
    if (report) qc.setQueryData(["report", id], report);
    qc.invalidateQueries({ queryKey: ["report", id] });
    qc.invalidateQueries({ queryKey: ["reports"] });
  };
  return {
    claim: useMutation({
      mutationFn: async () => (await api.post<ReportDetail>(`/reports/${id}/claim/`)).data,
      onSuccess: done,
    }),
    unclaim: useMutation({
      mutationFn: async () => (await api.post<ReportDetail>(`/reports/${id}/unclaim/`)).data,
      onSuccess: done,
    }),
    setStatus: useMutation({
      mutationFn: async (body: { status: ReportStatus; note?: string }) =>
        (await api.post<ReportDetail>(`/reports/${id}/status/`, body)).data,
      onSuccess: done,
    }),
    postUpdate: useMutation({
      mutationFn: async (form: FormData) => (await api.post(`/reports/${id}/updates/`, await withShrunkPhotos(form))).data,
      onSuccess: () => done(),
    }),
    /** Rescuer: the dog is safe. Needs a photo; an admin checks it before the report leaves the map. */
    reportRescue: useMutation({
      mutationFn: async (form: FormData) =>
        (await api.post<ReportDetail>(`/reports/${id}/report-rescue/`, await withShrunkPhotos(form))).data,
      onSuccess: done,
    }),
    confirmRescue: useMutation({
      mutationFn: async (body: { note?: string } = {}) =>
        (await api.post<ReportDetail>(`/reports/${id}/confirm-rescue/`, body)).data,
      onSuccess: done,
    }),
    rejectRescue: useMutation({
      mutationFn: async (body: { reason: string }) =>
        (await api.post<ReportDetail>(`/reports/${id}/reject-rescue/`, body)).data,
      onSuccess: done,
    }),
    flag: useMutation({
      mutationFn: async (body: { reason: string; details?: string }) =>
        (await api.post(`/reports/${id}/flag/`, body)).data,
    }),
  };
}
