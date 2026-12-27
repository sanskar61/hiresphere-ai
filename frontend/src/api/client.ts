export type User = {
  id: string;
  name: string;
  email: string;
  role: "candidate" | "recruiter" | "platform_admin";
  photo_url: string | null;
};

export type OwnerBootstrapStatus = { available: boolean };

export type Job = {
  id: string;
  recruiter_id: string;
  title: string;
  company: string;
  location: string;
  job_category: string;
  employment_type: string;
  description: string;
  required_skills: string[];
  experience_requirements: string | null;
  original_url: string | null;
  status: "open" | "closed";
};

export type Application = {
  id: string;
  job_id: string;
  candidate_id: string;
  cover_letter: string;
  resume_filename: string | null;
  status:
    | "applied"
    | "under_review"
    | "screening"
    | "interview"
    | "offer"
    | "hired"
    | "rejected"
    | "withdrawn";
  created_at: string;
  job: Job;
  candidate_name?: string | null;
  candidate_email?: string | null;
  history: { status: Application["status"]; created_at: string }[];
};

export type CandidateProfile = {
  candidate_id: string;
  name: string;
  photo_url: string | null;
  headline: string;
  location: string;
  summary: string;
  skills: string[];
  it_skills: string[];
  experience_summary: string;
  education_summary: string;
  projects_summary: string;
  achievements_summary: string;
  career_preferences: string;
  profile_visible: boolean;
  profile_completion: number;
  updated_at: string | null;
};

export type AiImprovement = {
  improved_text: string;
  provider: string;
};

export type CandidateResume = {
  original_filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_at: string;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "same-origin",
    headers: {
      ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { detail?: string | { msg?: string }[] }
      | null;
    const detail = body?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg ?? "Invalid input").join(", ")
      : detail;
    throw new Error(message || `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  me: () => request<User>("/api/v1/auth/me"),
  ownerBootstrapStatus: () => request<OwnerBootstrapStatus>("/api/v1/auth/bootstrap-status"),
  bootstrapOwner: (values: { name: string; email: string; password: string }) =>
    request<User>("/api/v1/auth/bootstrap-owner", { method: "POST", body: JSON.stringify(values) }),
  register: (values: { name: string; email: string; password: string }) =>
    request<User>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(values) }),
  login: (values: { email: string; password: string }) =>
    request<User>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(values) }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  jobs: (search = "", offset = 0) => {
    const params = new URLSearchParams({ offset: String(offset), limit: "31", it_only: "true" });
    if (search) params.set("search", search);
    return request<Job[]>(`/api/v1/jobs?${params.toString()}`);
  },
  recruiterJobs: () => request<Job[]>("/api/v1/recruiter/jobs"),
  createJob: (values: Omit<Job, "id" | "recruiter_id" | "status">) =>
    request<Job>("/api/v1/jobs", { method: "POST", body: JSON.stringify(values) }),
  updateJob: (id: string, values: Omit<Job, "id" | "recruiter_id" | "status">) =>
    request<Job>(`/api/v1/recruiter/jobs/${id}`, { method: "PATCH", body: JSON.stringify(values) }),
  closeJob: (id: string) =>
    request<Job>(`/api/v1/recruiter/jobs/${id}/close`, { method: "POST" }),
  reopenJob: (id: string) =>
    request<Job>(`/api/v1/recruiter/jobs/${id}/reopen`, { method: "POST" }),
  applications: () => request<Application[]>("/api/v1/applications/me"),
  improveWithAi: (text: string, purpose: string, tone: string) =>
    request<AiImprovement>("/api/v1/ai/improve", {
      method: "POST",
      body: JSON.stringify({ text, purpose, tone }),
    }),
  recruiterApplications: () => request<Application[]>("/api/v1/recruiter/applications"),
  apply: (job_id: string, cover_letter: string, include_resume: boolean) =>
    request<Application>("/api/v1/applications", {
      method: "POST",
      body: JSON.stringify({ job_id, cover_letter, include_resume }),
    }),
  updateApplication: (id: string, status: Application["status"]) =>
    request<Application>(`/api/v1/recruiter/applications/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  withdraw: (id: string) =>
    request<Application>(`/api/v1/applications/${id}/withdraw`, { method: "POST" }),
  candidateProfile: () => request<CandidateProfile>("/api/v1/candidates/me/profile"),
  updateCandidateProfile: (
    values: Omit<CandidateProfile, "candidate_id" | "photo_url" | "updated_at" | "profile_completion">,
  ) =>
    request<CandidateProfile>("/api/v1/candidates/me/profile", {
      method: "PUT",
      body: JSON.stringify(values),
    }),
  searchCandidates: (search: string, location: string, skill: string, offset: number) => {
    const params = new URLSearchParams({ offset: String(offset), limit: "31" });
    if (search) params.set("search", search);
    if (location) params.set("location", location);
    if (skill) params.set("skill", skill);
    return request<CandidateProfile[]>(`/api/v1/recruiter/candidates?${params.toString()}`);
  },
  candidateResume: () =>
    request<CandidateResume | null>("/api/v1/candidates/me/resume"),
  uploadCandidateResume: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<CandidateResume>("/api/v1/candidates/me/resume", {
      method: "POST",
      body: formData,
    });
  },
  deleteCandidateResume: () =>
    request<void>("/api/v1/candidates/me/resume", { method: "DELETE" }),
  uploadProfilePhoto: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<{ photo_url: string }>("/api/v1/users/me/photo", {
      method: "POST",
      body: formData,
    });
  },
  deleteProfilePhoto: () =>
    request<void>("/api/v1/users/me/photo", { method: "DELETE" }),
};
