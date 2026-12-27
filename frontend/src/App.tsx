import { FormEvent, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { siCloudflare, siCoinbase, siDatadog, siStripe, siWipro } from "simple-icons";
import {
  api,
  Application,
  CandidateResume,
  CandidateProfile,
  Job,
  User,
} from "./api/client";

type View = "overview" | "jobs" | "applications" | "profile" | "resume" | "candidates";
type ApplicationStatus = Application["status"];
type AuthMode = "login" | "register" | "owner";

const statusLabels: Record<ApplicationStatus, string> = {
  applied: "Applied",
  under_review: "Under review",
  screening: "Screening",
  interview: "Interview",
  offer: "Offer",
  hired: "Hired",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};

const nextStages: Partial<Record<ApplicationStatus, ApplicationStatus[]>> = {
  applied: ["under_review", "rejected"],
  under_review: ["screening", "interview", "rejected"],
  screening: ["interview", "offer", "rejected"],
  interview: ["offer", "rejected"],
  offer: ["hired", "rejected"],
};

const inputClass =
  "mt-1.5 min-h-11 w-full rounded-lg border border-slate-200 bg-white px-3.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const JOBS_PER_PAGE = 30;

function Field({
  label,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <input className={inputClass} {...props} />
    </label>
  );
}

function ErrorMessage({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg border border-red-100 bg-red-50 px-3.5 py-3 text-sm text-red-700">
      {message}
    </p>
  );
}

function StatusBadge({ status }: { status: ApplicationStatus }) {
  const accent: Record<ApplicationStatus, string> = {
    applied: "bg-sky-50 text-sky-700",
    under_review: "bg-amber-50 text-amber-700",
    screening: "bg-violet-50 text-violet-700",
    interview: "bg-indigo-50 text-indigo-700",
    offer: "bg-emerald-50 text-emerald-700",
    hired: "bg-green-100 text-green-800",
    rejected: "bg-red-50 text-red-700",
    withdrawn: "bg-slate-100 text-slate-600",
  };
  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${accent[status]}`}>
      {statusLabels[status]}
    </span>
  );
}

export default function App() {
  const queryClient = useQueryClient();
  const [view, setView] = useState<View>("overview");
  const [search, setSearch] = useState("");
  const [jobOffset, setJobOffset] = useState(0);
  const [candidateSearch, setCandidateSearch] = useState("");
  const [candidateLocation, setCandidateLocation] = useState("");
  const [candidateSkill, setCandidateSkill] = useState("");
  const [candidateOffset, setCandidateOffset] = useState(0);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [photoRevision, setPhotoRevision] = useState(0);
  const [authError, setAuthError] = useState("");
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [editingJob, setEditingJob] = useState<Job | null>(null);
  const [coverLetter, setCoverLetter] = useState("");
  const [attachResume, setAttachResume] = useState(false);
  const meQuery = useQuery({ queryKey: ["me"], queryFn: api.me, retry: false });
  const user = meQuery.data;
  const isStaff = user?.role !== undefined && user.role !== "candidate";
  const isAdmin = user?.role === "platform_admin";
  const bootstrapQuery = useQuery({
    queryKey: ["owner-bootstrap"],
    queryFn: api.ownerBootstrapStatus,
    enabled: !user,
    retry: false,
  });

  const jobsQuery = useQuery({
    queryKey: ["jobs", search, jobOffset],
    queryFn: () => api.jobs(search, jobOffset),
    enabled: !user || !isStaff,
  });
  const applicationsQuery = useQuery({
    queryKey: ["applications", user?.id],
    queryFn: isStaff ? api.recruiterApplications : api.applications,
    enabled: !!user,
  });
  const recruiterJobsQuery = useQuery({
    queryKey: ["recruiter-jobs", user?.id],
    queryFn: api.recruiterJobs,
    enabled: isStaff,
  });
  const candidateProfileQuery = useQuery({
    queryKey: ["candidate-profile", user?.id],
    queryFn: api.candidateProfile,
    enabled: user?.role === "candidate",
  });
  const candidateResumeQuery = useQuery({
    queryKey: ["candidate-resume", user?.id],
    queryFn: api.candidateResume,
    enabled: user?.role === "candidate",
  });
  const candidateDirectoryQuery = useQuery({
    queryKey: ["candidate-directory", candidateSearch, candidateLocation, candidateSkill, candidateOffset],
    queryFn: () =>
      api.searchCandidates(candidateSearch, candidateLocation, candidateSkill, candidateOffset),
    enabled: isStaff && view === "candidates",
  });

  const authMutation = useMutation({
    mutationFn: (values: { name?: string; email: string; password: string }) =>
      authMode === "owner"
        ? api.bootstrapOwner({ name: values.name ?? "", email: values.email, password: values.password })
        : authMode === "register"
        ? api.register({ name: values.name ?? "", email: values.email, password: values.password })
        : api.login({ email: values.email, password: values.password }),
    onSuccess: (account) => {
      queryClient.setQueryData(["me"], account);
      void queryClient.invalidateQueries({ queryKey: ["owner-bootstrap"] });
      setAuthError("");
    },
    onError: (error) => setAuthError(error.message),
  });
  const logoutMutation = useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      queryClient.clear();
      setSelectedJob(null);
    },
  });
  const applyMutation = useMutation({
    mutationFn: ({ jobId, letter, includeResume }: { jobId: string; letter: string; includeResume: boolean }) =>
      api.apply(jobId, letter, includeResume),
    onSuccess: () => {
      setSelectedJob(null);
      setCoverLetter("");
      void queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });
  const publishMutation = useMutation({
    mutationFn: api.createJob,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["recruiter-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
  const closeJobMutation = useMutation({
    mutationFn: api.closeJob,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["recruiter-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
  const reopenJobMutation = useMutation({
    mutationFn: api.reopenJob,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["recruiter-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
  const editJobMutation = useMutation({
    mutationFn: ({ id, values }: { id: string; values: Omit<Job, "id" | "recruiter_id" | "status"> }) =>
      api.updateJob(id, values),
    onSuccess: () => {
      setEditingJob(null);
      void queryClient.invalidateQueries({ queryKey: ["recruiter-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
  const updateMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ApplicationStatus }) =>
      api.updateApplication(id, status),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["applications"] }),
  });
  const withdrawMutation = useMutation({
    mutationFn: api.withdraw,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["applications"] }),
  });
  const saveCandidateProfileMutation = useMutation({
    mutationFn: api.updateCandidateProfile,
    onSuccess: (profile) => {
      queryClient.setQueryData(["candidate-profile", user?.id], profile);
      queryClient.setQueryData<User>(["me"], (current) =>
        current ? { ...current, name: profile.name } : current,
      );
    },
  });
  const uploadResumeMutation = useMutation({
    mutationFn: api.uploadCandidateResume,
    onSuccess: (resume) => {
      queryClient.setQueryData(["candidate-resume", user?.id], resume);
      void queryClient.invalidateQueries({ queryKey: ["candidate-profile", user?.id] });
    },
  });
  const deleteResumeMutation = useMutation({
    mutationFn: api.deleteCandidateResume,
    onSuccess: () => {
      queryClient.setQueryData(["candidate-resume", user?.id], null);
      void queryClient.invalidateQueries({ queryKey: ["candidate-profile", user?.id] });
    },
  });
  const uploadPhotoMutation = useMutation({
    mutationFn: api.uploadProfilePhoto,
    onSuccess: ({ photo_url }) => {
      queryClient.setQueryData<User>(["me"], (current) =>
        current ? { ...current, photo_url } : current,
      );
      void queryClient.invalidateQueries({ queryKey: ["candidate-profile", user?.id] });
      setPhotoRevision((revision) => revision + 1);
    },
  });
  const deletePhotoMutation = useMutation({
    mutationFn: api.deleteProfilePhoto,
    onSuccess: () => {
      queryClient.setQueryData<User>(["me"], (current) =>
        current ? { ...current, photo_url: null } : current,
      );
      void queryClient.invalidateQueries({ queryKey: ["candidate-profile", user?.id] });
      setPhotoRevision((revision) => revision + 1);
    },
  });

  const applications = applicationsQuery.data ?? [];
  const openJobs = jobsQuery.data ?? [];
  const visibleJobs = openJobs.slice(0, JOBS_PER_PAGE);
  const hasNextJobs = openJobs.length > JOBS_PER_PAGE;
  const updateJobSearch = (value: string) => {
    setSearch(value);
    setJobOffset(0);
  };
  const counts = useMemo(
    () => ({
      total: applications.length,
      review: applications.filter((application) =>
        ["applied", "under_review", "screening"].includes(application.status),
      ).length,
      interviews: applications.filter((application) => application.status === "interview").length,
      offers: applications.filter((application) =>
        ["offer", "hired"].includes(application.status),
      ).length,
    }),
    [applications],
  );

  function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    authMutation.mutate({
      name: String(form.get("name") ?? ""),
      email: String(form.get("email") ?? ""),
      password: String(form.get("password") ?? ""),
    });
  }

  function submitJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const values = {
      title: String(form.get("title") ?? ""),
      company: String(form.get("company") ?? ""),
      location: String(form.get("location") ?? ""),
      job_category: String(form.get("job_category") ?? "Other"),
      employment_type: String(form.get("employment_type") ?? ""),
      description: String(form.get("description") ?? ""),
      required_skills: String(form.get("required_skills") ?? "")
        .split(",")
        .map((skill) => skill.trim())
        .filter(Boolean),
      experience_requirements: String(form.get("experience_requirements") ?? "").trim() || null,
      original_url: String(form.get("original_url") ?? "").trim() || null,
    };
    if (editingJob) {
      editJobMutation.mutate({ id: editingJob.id, values });
    } else {
      publishMutation.mutate(values);
    }
    if (!editingJob) event.currentTarget.reset();
  }

  function submitCandidateProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    saveCandidateProfileMutation.mutate({
      name: String(form.get("name") ?? ""),
      headline: String(form.get("headline") ?? ""),
      location: String(form.get("location") ?? ""),
      summary: String(form.get("summary") ?? ""),
      skills: String(form.get("skills") ?? "")
        .split(",")
        .map((skill) => skill.trim())
        .filter(Boolean),
      it_skills: String(form.get("it_skills") ?? "")
        .split(",")
        .map((skill) => skill.trim())
        .filter(Boolean),
      experience_summary: String(form.get("experience_summary") ?? ""),
      education_summary: String(form.get("education_summary") ?? ""),
      projects_summary: String(form.get("projects_summary") ?? ""),
      achievements_summary: String(form.get("achievements_summary") ?? ""),
      career_preferences: String(form.get("career_preferences") ?? ""),
      profile_visible: form.get("profile_visible") === "on",
    });
  }

  if (!user) {
    return (
      <PublicPage
        mode={authMode}
        setMode={setAuthMode}
        ownerSetupAvailable={bootstrapQuery.data?.available ?? false}
        onSubmit={submitAuth}
        error={authError || jobsQuery.error?.message || bootstrapQuery.error?.message}
        submitting={authMutation.isPending}
        jobs={visibleJobs}
        search={search}
        setSearch={updateJobSearch}
        hasPrevious={jobOffset > 0}
        hasNext={hasNextJobs}
        onPrevious={() => setJobOffset((offset) => Math.max(0, offset - JOBS_PER_PAGE))}
        onNext={() => setJobOffset((offset) => offset + JOBS_PER_PAGE)}
        onApply={(job) => {
          setSelectedJob(job);
          setAuthError("Sign in or create a candidate account to apply.");
        }}
        selectedJob={selectedJob}
      />
    );
  }

  const nav: { id: View; label: string }[] = isStaff
    ? [
        { id: "overview", label: "Overview" },
        { id: "jobs", label: "Job management" },
        { id: "applications", label: "Applicants" },
        { id: "candidates", label: "Find candidates" },
      ]
    : [
        { id: "overview", label: "Overview" },
        { id: "jobs", label: "Find jobs" },
        { id: "applications", label: "My applications" },
        { id: "profile", label: "My profile" },
        { id: "resume", label: "Resume maker" },
      ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-[72px] max-w-[1440px] items-center justify-between px-5 lg:px-10">
          <a className="text-xl font-bold tracking-tight text-brand" href="/" aria-label="HireSphere home">
            HireSphere<span className="text-slate-900"> AI</span>
          </a>
          <div className="flex items-center gap-3">
            <ProfilePhotoControl
              name={user.name}
              photoUrl={user.photo_url}
              revision={photoRevision}
              onUpload={(file) => uploadPhotoMutation.mutate(file)}
              onDelete={() => deletePhotoMutation.mutate()}
              uploading={uploadPhotoMutation.isPending}
              deleting={deletePhotoMutation.isPending}
              compact
            />
            <div className="hidden text-right sm:block">
              <p className="text-sm font-semibold">{user.name}</p>
              <p className="text-xs capitalize text-slate-500">{user.role}</p>
            </div>
            <button
              onClick={() => logoutMutation.mutate()}
              className="min-h-10 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1440px] gap-8 px-5 py-8 lg:grid-cols-[230px_minmax(0,1fr)] lg:px-10">
        <aside>
          <p className="px-3 pb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">Workspace</p>
          <nav aria-label="Main navigation" className="flex gap-2 overflow-auto lg:flex-col">
            {nav.map((item) => (
              <button
                key={item.id}
                onClick={() => {
                  setView(item.id);
                  setSelectedJob(null);
                }}
                aria-current={view === item.id ? "page" : undefined}
                className={`min-h-11 whitespace-nowrap rounded-lg px-3 text-left text-sm font-medium transition ${
                  view === item.id
                    ? "bg-indigo-50 text-brand"
                    : "text-slate-600 hover:bg-white hover:text-slate-900"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>
          <div className="mt-8 hidden rounded-xl border border-slate-200 bg-white p-4 lg:block">
            <p className="text-sm font-semibold">Human-led by design</p>
            <p className="mt-2 text-xs leading-5 text-slate-500">
              Application stages are updated by recruiters, never decided automatically by AI.
            </p>
          </div>
        </aside>

        <main className="min-w-0">
          <div className="mb-7">
            <p className="text-sm text-slate-500">{isAdmin ? "Platform owner workspace" : isStaff ? "Recruiting workspace" : "Candidate workspace"}</p>
            <h1 className="mt-1 text-3xl font-bold tracking-tight">
              {view === "overview" ? `Welcome, ${user.name.split(" ")[0]}` : nav.find((item) => item.id === view)?.label}
            </h1>
            {isAdmin && (
              <ErrorMessage message={uploadPhotoMutation.error?.message || deletePhotoMutation.error?.message} />
            )}
          </div>

          {view === "overview" && (
            <Overview
              user={user}
              profile={candidateProfileQuery.data}
              counts={counts}
              jobs={isStaff ? recruiterJobsQuery.data ?? [] : jobsQuery.data ?? []}
              applications={applications}
              onNavigate={setView}
              onApply={(job) => {
                setSelectedJob(job);
                setView("jobs");
              }}
            />
          )}

          {view === "jobs" &&
            (isStaff ? (
              <RecruiterJobs
                jobs={recruiterJobsQuery.data ?? []}
                onSubmit={submitJob}
                editingJob={editingJob}
                onEdit={(job) => {
                  editJobMutation.reset();
                  setEditingJob(job);
                }}
                onCancelEdit={() => setEditingJob(null)}
                error={editingJob ? editJobMutation.error?.message : publishMutation.error?.message}
                success={editingJob ? editJobMutation.isSuccess : publishMutation.isSuccess}
                submitting={editingJob ? editJobMutation.isPending : publishMutation.isPending}
                onClose={(id) => closeJobMutation.mutate(id)}
                onReopen={(id) => reopenJobMutation.mutate(id)}
                canReopen={isAdmin}
                closeError={closeJobMutation.error?.message || reopenJobMutation.error?.message}
              />
            ) : (
              <CandidateJobs
                jobs={visibleJobs}
                applications={applications}
                search={search}
                setSearch={updateJobSearch}
                hasPrevious={jobOffset > 0}
                hasNext={hasNextJobs}
                onPrevious={() => setJobOffset((offset) => Math.max(0, offset - JOBS_PER_PAGE))}
                onNext={() => setJobOffset((offset) => offset + JOBS_PER_PAGE)}
                selectedJob={selectedJob}
                setSelectedJob={setSelectedJob}
                coverLetter={coverLetter}
                setCoverLetter={setCoverLetter}
                onApply={() => {
                  if (selectedJob) {
                    applyMutation.mutate({
                      jobId: selectedJob.id,
                      letter: coverLetter,
                      includeResume: attachResume,
                    });
                  }
                }}
                error={applyMutation.error?.message || uploadResumeMutation.error?.message}
                submitting={applyMutation.isPending}
                resume={candidateResumeQuery.data}
                onUploadResume={(file) =>
                  uploadResumeMutation.mutate(file, { onSuccess: () => setAttachResume(true) })
                }
                uploadingResume={uploadResumeMutation.isPending}
                attachResume={attachResume}
                setAttachResume={setAttachResume}
              />
            ))}

          {view === "applications" && (
            <ApplicationsView
              applications={applications}
              recruiter={isStaff}
              onUpdate={(id, stage) => updateMutation.mutate({ id, status: stage })}
              onWithdraw={(id) => withdrawMutation.mutate(id)}
              error={applicationsQuery.error?.message || updateMutation.error?.message || withdrawMutation.error?.message}
            />
          )}

          {view === "profile" && user.role === "candidate" && (
            <CandidateProfileEditor
              profile={candidateProfileQuery.data}
              photoRevision={photoRevision}
              onUploadPhoto={(file) => uploadPhotoMutation.mutate(file)}
              onDeletePhoto={() => deletePhotoMutation.mutate()}
              uploadingPhoto={uploadPhotoMutation.isPending}
              deletingPhoto={deletePhotoMutation.isPending}
              resume={candidateResumeQuery.data}
              loading={candidateProfileQuery.isLoading}
              error={candidateProfileQuery.error?.message || saveCandidateProfileMutation.error?.message || uploadResumeMutation.error?.message || deleteResumeMutation.error?.message || uploadPhotoMutation.error?.message || deletePhotoMutation.error?.message}
              success={saveCandidateProfileMutation.isSuccess}
              submitting={saveCandidateProfileMutation.isPending}
              onSubmit={submitCandidateProfile}
              onUploadResume={(file) => uploadResumeMutation.mutate(file)}
              onDeleteResume={() => deleteResumeMutation.mutate()}
              uploadingResume={uploadResumeMutation.isPending}
            />
          )}

          {view === "resume" && user.role === "candidate" && (
            <ResumeMaker profile={candidateProfileQuery.data} />
          )}

          {view === "candidates" && isStaff && (
            <CandidateDirectory
              profiles={candidateDirectoryQuery.data ?? []}
              search={candidateSearch}
              location={candidateLocation}
              skill={candidateSkill}
              onSearchChange={(value) => {
                setCandidateSearch(value);
                setCandidateOffset(0);
              }}
              onLocationChange={(value) => {
                setCandidateLocation(value);
                setCandidateOffset(0);
              }}
              onSkillChange={(value) => {
                setCandidateSkill(value);
                setCandidateOffset(0);
              }}
              hasPrevious={candidateOffset > 0}
              hasNext={(candidateDirectoryQuery.data?.length ?? 0) > JOBS_PER_PAGE}
              onPrevious={() => setCandidateOffset((offset) => Math.max(0, offset - JOBS_PER_PAGE))}
              onNext={() => setCandidateOffset((offset) => offset + JOBS_PER_PAGE)}
              loading={candidateDirectoryQuery.isLoading}
              error={candidateDirectoryQuery.error?.message}
            />
          )}
        </main>
      </div>
      <AiAssistant />
    </div>
  );
}

function AiAssistant() {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [purpose, setPurpose] = useState("resume");
  const [tone, setTone] = useState("professional");
  const [copied, setCopied] = useState(false);
  const improvementMutation = useMutation({
    mutationFn: () => api.improveWithAi(text, purpose, tone),
  });

  const applyPreset = (preset: string) => {
    setPurpose(preset);
    setOpen(true);
  };

  return (
    <>
      <div className="fixed bottom-5 right-5 z-40 flex flex-col items-end gap-2">
        <button type="button" onClick={() => applyPreset("resume")} className="hidden rounded-full border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 shadow-sm hover:border-indigo-200 hover:text-brand sm:block">Improve text</button>
        <button type="button" onClick={() => setOpen((current) => !current)} aria-expanded={open} className="grid size-14 place-items-center rounded-full bg-slate-900 text-sm font-bold text-white shadow-xl ring-4 ring-white hover:bg-brand" aria-label="Open AI writing assistant">
          AI
        </button>
      </div>
      {open && (
        <aside className="fixed bottom-24 right-5 z-40 flex max-h-[calc(100vh-120px)] w-[calc(100vw-40px)] max-w-md flex-col rounded-xl border border-slate-200 bg-white shadow-2xl" aria-label="AI writing assistant">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div><p className="font-bold">AI writing assistant</p><p className="mt-0.5 text-xs text-slate-500">Improve professional text</p></div>
            <button type="button" onClick={() => setOpen(false)} className="grid size-9 place-items-center rounded-lg text-slate-500 hover:bg-slate-100" aria-label="Close AI assistant">×</button>
          </div>
          <div className="overflow-y-auto p-5">
            <div className="grid grid-cols-2 gap-3">
              <label className="text-xs font-semibold text-slate-600">Purpose
                <select value={purpose} onChange={(event) => setPurpose(event.target.value)} className={`${inputClass} mt-1.5`}>
                  <option value="resume">Resume</option>
                  <option value="profile">Candidate profile</option>
                  <option value="cover_letter">Cover letter</option>
                  <option value="job_description">Job description</option>
                  <option value="job_search">Job search</option>
                  <option value="general">General text</option>
                </select>
              </label>
              <label className="text-xs font-semibold text-slate-600">Tone
                <select value={tone} onChange={(event) => setTone(event.target.value)} className={`${inputClass} mt-1.5`}>
                  <option value="professional">Professional</option>
                  <option value="concise">Concise</option>
                  <option value="confident">Confident</option>
                  <option value="friendly">Friendly</option>
                </select>
              </label>
            </div>
            <label className="mt-4 block text-xs font-semibold text-slate-600">Text to improve
              <textarea value={text} onChange={(event) => setText(event.target.value)} rows={7} maxLength={12000} placeholder="Paste a resume summary, profile description, cover letter, or job description…" className={`${inputClass} mt-1.5 resize-none py-3`} />
            </label>
            <ErrorMessage message={improvementMutation.error?.message} />
            <button type="button" disabled={text.trim().length < 3 || improvementMutation.isPending} onClick={() => improvementMutation.mutate()} className="mt-4 min-h-11 w-full rounded-lg bg-brand px-4 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50">
              {improvementMutation.isPending ? "Improving…" : "Improve with AI"}
            </button>
            {improvementMutation.data && (
              <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-xs font-bold uppercase tracking-wide text-emerald-800">Improved text</p>
                  <button type="button" onClick={async () => { await navigator.clipboard.writeText(improvementMutation.data!.improved_text); setCopied(true); window.setTimeout(() => setCopied(false), 1500); }} className="text-xs font-semibold text-emerald-800 hover:text-emerald-950">{copied ? "Copied" : "Copy"}</button>
                </div>
                <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-700">{improvementMutation.data.improved_text}</p>
                <p className="mt-3 text-[11px] text-slate-500">Provider: {improvementMutation.data.provider}</p>
              </div>
            )}
          </div>
        </aside>
      )}
    </>
  );
}

function PublicPage({
  mode,
  setMode,
  ownerSetupAvailable,
  onSubmit,
  error,
  submitting,
  jobs,
  search,
  setSearch,
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
  onApply,
  selectedJob,
}: {
  mode: AuthMode;
  setMode: (mode: AuthMode) => void;
  ownerSetupAvailable: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  error?: string;
  submitting: boolean;
  jobs: Job[];
  search: string;
  setSearch: (search: string) => void;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  onApply: (job: Job) => void;
  selectedJob: Job | null;
}) {
  return (
    <div id="top" className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-[72px] max-w-7xl items-center justify-between px-5 lg:px-10">
          <a className="text-xl font-bold tracking-tight text-brand" href="/">HireSphere<span className="text-slate-900"> AI</span></a>
          <div className="flex items-center gap-3">
            <a href="#open-roles" className="hidden text-sm font-semibold text-slate-600 hover:text-brand sm:block">Explore jobs</a>
            <button type="button" onClick={() => setMode("login")} className="min-h-10 rounded-lg border border-slate-200 px-4 text-sm font-semibold text-slate-700 hover:border-indigo-200 hover:text-brand">Sign in</button>
          </div>
        </div>
      </header>
      <section className="border-b border-slate-200 bg-white">
        <div className="mx-auto grid max-w-7xl items-center gap-10 px-5 py-10 lg:grid-cols-[1.18fr_0.82fr] lg:px-10 lg:py-16">
          <div>
            <span className="inline-flex rounded-full bg-indigo-50 px-3.5 py-2 text-xs font-bold uppercase tracking-wide text-brand">
              Software engineering opportunities
            </span>
            <h1 className="mt-5 max-w-3xl text-4xl font-bold leading-[1.08] tracking-tight sm:text-5xl lg:text-[58px]">
              Build what the future runs on.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-7 text-slate-600 sm:text-lg">
              Explore verified software, engineering, DevOps, data, cloud, and automation roles from teams hiring in India.
            </p>
            <div className="mt-7 flex flex-col gap-3 sm:flex-row">
              <a href="#open-roles" className="min-h-12 rounded-lg bg-brand px-5 py-3 text-center font-semibold text-white shadow-sm hover:bg-indigo-700">
                Explore software jobs
              </a>
              <button type="button" onClick={() => setMode("register")} className="min-h-12 rounded-lg border border-slate-200 px-5 py-3 font-semibold text-slate-700 hover:border-indigo-200 hover:text-brand">
                Create candidate account
              </button>
            </div>
            <div className="mt-8 grid max-w-xl grid-cols-3 gap-3 border-t border-slate-100 pt-5">
              <div><p className="text-2xl font-bold">{jobs.length ? `${jobs.length}+` : "Live"}</p><p className="mt-1 text-xs text-slate-500">Open roles</p></div>
              <div><p className="text-2xl font-bold">India</p><p className="mt-1 text-xs text-slate-500">Primary market</p></div>
              <div><p className="text-2xl font-bold">Human</p><p className="mt-1 text-xs text-slate-500">Hiring decisions</p></div>
            </div>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-6 sm:p-8">
            <div className="flex flex-wrap rounded-lg bg-slate-200/70 p-1" role="tablist" aria-label="Account options">
              <button type="button" className={`flex-1 rounded-md px-2 py-2 text-sm font-semibold ${mode === "login" ? "bg-white shadow-sm" : "text-slate-600"}`} onClick={() => setMode("login")}>Sign in</button>
              <button type="button" className={`flex-1 rounded-md px-2 py-2 text-sm font-semibold ${mode === "register" ? "bg-white shadow-sm" : "text-slate-600"}`} onClick={() => setMode("register")}>Candidate</button>
              {ownerSetupAvailable && <button type="button" className={`flex-1 rounded-md px-2 py-2 text-sm font-semibold ${mode === "owner" ? "bg-white shadow-sm" : "text-slate-600"}`} onClick={() => setMode("owner")}>Set up owner</button>}
            </div>
            <h2 className="mt-6 text-xl font-bold">{mode === "login" ? "Welcome back" : mode === "owner" ? "Set up your owner account" : "Start your candidate profile"}</h2>
            <p className="mt-1 text-sm text-slate-500">
              {mode === "login" ? "Sign in to manage your hiring journey." : mode === "owner" ? "Create the first owner account, or claim your existing account by confirming its password. Setup closes after the first owner is set." : "Create an account to apply and track applications."}
            </p>
            <form className="mt-5 space-y-4" onSubmit={onSubmit}>
              {mode !== "login" && <Field label="Full name" name="name" autoComplete="name" minLength={2} maxLength={160} required />}
              <Field label="Email address" name="email" type="email" autoComplete="email" required />
              <Field label="Password" name="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "login" ? 1 : 12} required />
              <ErrorMessage message={error} />
              <button disabled={submitting} className="min-h-11 w-full rounded-lg bg-brand px-4 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">
                {submitting ? "Please wait…" : mode === "login" ? "Sign in" : mode === "owner" ? "Create owner account" : "Create candidate account"}
              </button>
            </form>
            <p className="mt-4 text-xs leading-5 text-slate-500">{mode === "owner" ? "Owner setup is available only for the initial local development setup. If you already registered, enter the same email and password to promote that account. Public candidate registration cannot create owner access." : "Candidate accounts cannot grant themselves recruiter or owner access."}</p>
          </div>
        </div>
      </section>
      <section id="open-roles" className="mx-auto max-w-7xl px-5 py-12 lg:px-10 lg:py-16">
        <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-end">
          <div>
            <p className="text-sm font-bold uppercase tracking-wide text-brand">Open opportunities</p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight">Software engineering roles</h2>
            <p className="mt-2 text-sm text-slate-500">Search by title, company, location, or skill.</p>
          </div>
          <div className="w-full lg:w-[420px]">
            <label htmlFor="job-search" className="sr-only">Search jobs</label>
            <input id="job-search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search React, DevOps, Bengaluru…" aria-label="Search jobs" className={`${inputClass} mt-0`} />
          </div>
        </div>
        <div className="mt-5 flex gap-2 overflow-x-auto pb-1">
          {["Software", "DevOps", "Data", "Cloud", "Automation"].map((term) => (
            <button key={term} type="button" onClick={() => setSearch(term)} className={`shrink-0 rounded-full border px-3.5 py-2 text-sm font-semibold ${search.toLowerCase() === term.toLowerCase() ? "border-indigo-600 bg-indigo-50 text-brand" : "border-slate-200 bg-white text-slate-600 hover:border-indigo-200 hover:text-brand"}`}>{term}</button>
          ))}
          {search && <button type="button" onClick={() => setSearch("")} className="shrink-0 rounded-full px-3.5 py-2 text-sm font-semibold text-slate-500 hover:text-red-700">Clear</button>}
        </div>
        <div className="mt-7 grid gap-4 md:grid-cols-2">
          {jobs.map((job) => (
            <JobCard key={job.id} job={job} onApply={() => onApply(job)} />
          ))}
          {!jobs.length && <EmptyState title="No open jobs found" detail="Check back soon or try a different search." />}
        </div>
        <JobPagination
          hasPrevious={hasPrevious}
          hasNext={hasNext}
          onPrevious={onPrevious}
          onNext={onNext}
        />
      </section>
      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex min-h-16 max-w-7xl items-center justify-center px-5 text-sm text-slate-500 lg:px-10">
          <p>Created by <span className="font-semibold text-slate-800">Sanskar Upadhyay</span></p>
        </div>
      </footer>
      {selectedJob && (
        <div className="fixed inset-x-4 bottom-4 z-20 mx-auto max-w-md rounded-xl border border-indigo-200 bg-white p-4 shadow-xl">
          <p className="font-semibold">{selectedJob.title}</p>
          <p className="mt-1 text-sm text-slate-600">{selectedJob.company} · Sign in or create a candidate account to apply.</p>
          <a className="mt-3 inline-block text-sm font-semibold text-brand" href="#top" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}>Go to account form ↑</a>
        </div>
      )}
    </div>
  );
}

function Overview({
  user,
  profile,
  counts,
  jobs,
  applications,
  onNavigate,
  onApply,
}: {
  user: User;
  profile?: CandidateProfile;
  counts: { total: number; review: number; interviews: number; offers: number };
  jobs: Job[];
  applications: Application[];
  onNavigate: (view: View) => void;
  onApply: (job: Job) => void;
}) {
  const isRecruiter = user.role !== "candidate";
  const metrics = isRecruiter
    ? [
        { label: "Open roles", value: jobs.filter((job) => job.status === "open").length, accent: "bg-indigo-50 text-brand" },
        { label: "Applicants", value: counts.total, accent: "bg-sky-50 text-sky-700" },
        { label: "Awaiting review", value: counts.review, accent: "bg-amber-50 text-amber-700" },
        { label: "Interviews & offers", value: counts.interviews + counts.offers, accent: "bg-green-50 text-green-700" },
      ]
    : [
        { label: "Applications", value: counts.total, accent: "bg-indigo-50 text-brand" },
        { label: "Under review", value: counts.review, accent: "bg-amber-50 text-amber-700" },
        { label: "Interviews", value: counts.interviews, accent: "bg-sky-50 text-sky-700" },
        { label: "Offers", value: counts.offers, accent: "bg-green-50 text-green-700" },
      ];
  return (
    <div>
      {user.role === "candidate" && (
        <section className="mb-6 flex flex-wrap items-center justify-between gap-5 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="flex items-center gap-4">
            <div className="grid size-14 place-items-center rounded-full bg-indigo-50 text-xl font-bold text-indigo-700">
              {profile?.name.slice(0, 1).toUpperCase() || user.name.slice(0, 1).toUpperCase()}
            </div>
            <div>
              <h2 className="font-bold">{profile?.name || user.name}</h2>
              <p className="mt-1 text-sm text-slate-500">{profile?.headline || "Add your resume, skills, and experience to complete your profile."}</p>
            </div>
          </div>
          <div className="flex min-w-48 items-center gap-4">
            <div className="flex-1">
              <div className="flex justify-between text-xs font-semibold">
                <span>Profile</span><span>{profile?.profile_completion ?? 8}%</span>
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full rounded-full bg-green-500" style={{ width: `${profile?.profile_completion ?? 8}%` }} />
              </div>
            </div>
            <button onClick={() => onNavigate("profile")} className="rounded-lg bg-brand px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700">
              {profile?.profile_completion && profile.profile_completion > 8 ? "View profile" : "Build profile"}
            </button>
          </div>
        </section>
      )}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => (
          <article key={metric.label} className="rounded-xl border border-slate-200 bg-white p-5">
            <p className="text-sm text-slate-500">{metric.label}</p>
            <div className="mt-4 flex items-center justify-between">
              <p className="text-3xl font-bold">{metric.value}</p>
              <span className={`rounded-lg px-3 py-2 text-xs font-semibold ${metric.accent}`}>Live</span>
            </div>
          </article>
        ))}
      </div>
      <div className="mt-8 grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-bold">{isRecruiter ? "Recent applicants" : "Recent applications"}</h2>
              <p className="mt-1 text-sm text-slate-500">Your latest recruitment activity</p>
            </div>
            <button onClick={() => onNavigate("applications")} className="text-sm font-semibold text-brand">View all</button>
          </div>
          <div className="mt-5 divide-y divide-slate-100">
            {applications.slice(0, 4).map((application) => (
              <div key={application.id} className="flex flex-wrap items-center justify-between gap-3 py-4 first:pt-0">
                <div>
                  <p className="font-semibold">{application.job.title}</p>
                  <p className="mt-1 text-sm text-slate-500">{isRecruiter ? application.candidate_name : application.job.company}</p>
                </div>
                <StatusBadge status={application.status} />
              </div>
            ))}
            {!applications.length && <EmptyState title="Nothing here yet" detail={isRecruiter ? "Applicants will appear when candidates apply." : "Apply to a role to see its progress here."} />}
          </div>
        </section>
        <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-bold">{isRecruiter ? "Managed roles" : "Roles to explore"}</h2>
              <p className="mt-1 text-sm text-slate-500">Fresh opportunities from hiring teams</p>
            </div>
            <button onClick={() => onNavigate("jobs")} className="text-sm font-semibold text-brand">{isRecruiter ? "Manage" : "Explore"}</button>
          </div>
          <div className="mt-5 space-y-3">
            {jobs.slice(0, 3).map((job) => (
              <button key={job.id} onClick={() => onApply(job)} className="block w-full rounded-lg border border-slate-100 p-3.5 text-left hover:border-indigo-200 hover:bg-indigo-50/30">
                <p className="font-semibold">{job.title}</p>
                <p className="mt-1 text-sm text-slate-500">{job.company} · {job.location}</p>
              </button>
            ))}
            {!jobs.length && <EmptyState title="No jobs yet" detail={isRecruiter ? "Create your first role to get started." : "No open roles are available right now."} />}
          </div>
        </section>
      </div>
    </div>
  );
}

function ProfileAvatar({
  name,
  photoUrl,
  revision = 0,
  compact = false,
}: {
  name: string;
  photoUrl?: string | null;
  revision?: number;
  compact?: boolean;
}) {
  const size = compact ? "size-10 text-base" : "size-16 text-2xl";
  return (
    <div className={`grid shrink-0 place-items-center overflow-hidden rounded-full bg-indigo-50 font-bold text-indigo-700 ${size}`}>
      {photoUrl ? (
        <img
          src={`${photoUrl}?v=${revision}`}
          alt={`${name}'s profile`}
          className="size-full object-cover"
        />
      ) : (
        name.trim().slice(0, 1).toUpperCase() || "?"
      )}
    </div>
  );
}

function ProfilePhotoControl({
  name,
  photoUrl,
  revision,
  onUpload,
  onDelete,
  uploading,
  deleting,
  compact = false,
}: {
  name: string;
  photoUrl?: string | null;
  revision: number;
  onUpload: (file: File) => void;
  onDelete: () => void;
  uploading: boolean;
  deleting: boolean;
  compact?: boolean;
}) {
  return (
    <div className={`flex items-center ${compact ? "gap-2" : "gap-4"}`}>
      <ProfileAvatar name={name} photoUrl={photoUrl} revision={revision} compact={compact} />
      <div className="flex flex-col items-start gap-1">
        <label className="cursor-pointer text-xs font-semibold text-brand hover:text-indigo-800">
          {uploading ? "Uploading…" : compact ? "Update photo" : "Upload profile photo"}
          <input
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            disabled={uploading || deleting}
            className="sr-only"
            onChange={(event) => {
              const file = event.currentTarget.files?.[0];
              if (file) onUpload(file);
              event.currentTarget.value = "";
            }}
          />
        </label>
        {photoUrl && (
          <button
            type="button"
            onClick={onDelete}
            disabled={uploading || deleting}
            className="text-xs font-medium text-slate-500 hover:text-red-700 disabled:opacity-60"
          >
            {deleting ? "Removing…" : "Remove"}
          </button>
        )}
        {!compact && <span className="text-xs text-slate-500">JPG, PNG, or WebP · up to 3 MB</span>}
      </div>
    </div>
  );
}

function ResumeMaker({ profile }: { profile?: CandidateProfile }) {
  const [activeSection, setActiveSection] = useState("summary");
  const [summary, setSummary] = useState(profile?.summary ?? "");
  const [experience, setExperience] = useState(profile?.experience_summary ?? "");
  const [education, setEducation] = useState(profile?.education_summary ?? "");
  const [projects, setProjects] = useState(profile?.projects_summary ?? "");
  const [achievements, setAchievements] = useState(profile?.achievements_summary ?? "");
  useEffect(() => {
    if (!profile) return;
    setSummary((current) => current || profile.summary || "");
    setExperience((current) => current || profile.experience_summary || "");
    setEducation((current) => current || profile.education_summary || "");
    setProjects((current) => current || profile.projects_summary || "");
    setAchievements((current) => current || profile.achievements_summary || "");
  }, [profile]);

  const aiMutation = useMutation({
    mutationFn: ({ text, purpose }: { text: string; purpose: string }) =>
      api.improveWithAi(text, purpose, "professional"),
  });

  const improveSection = () => {
    const sectionText = activeSection === "summary" ? summary
      : activeSection === "experience" ? experience
      : activeSection === "education" ? education
      : activeSection === "projects" ? projects
      : achievements;
    aiMutation.mutate(
      { text: sectionText, purpose: activeSection === "summary" ? "resume" : activeSection },
      {
        onSuccess: (result) => {
          if (activeSection === "summary") setSummary(result.improved_text);
          if (activeSection === "experience") setExperience(result.improved_text);
          if (activeSection === "education") setEducation(result.improved_text);
          if (activeSection === "projects") setProjects(result.improved_text);
          if (activeSection === "achievements") setAchievements(result.improved_text);
        },
      },
    );
  };

  const sectionValue = activeSection === "summary" ? summary
    : activeSection === "experience" ? experience
    : activeSection === "education" ? education
    : activeSection === "projects" ? projects
    : achievements;
  const setSectionValue = (value: string) => {
    if (activeSection === "summary") setSummary(value);
    if (activeSection === "experience") setExperience(value);
    if (activeSection === "education") setEducation(value);
    if (activeSection === "projects") setProjects(value);
    if (activeSection === "achievements") setAchievements(value);
  };

  const copyResume = async () => {
    const text = [
      profile?.name,
      profile?.headline,
      profile?.location,
      "",
      "PROFESSIONAL SUMMARY",
      summary,
      "",
      "SKILLS",
      [...(profile?.skills ?? []), ...(profile?.it_skills ?? [])].join(" • "),
      "",
      "EXPERIENCE",
      experience,
      "",
      "EDUCATION",
      education,
      "",
      "PROJECTS",
      projects,
      "",
      "ACHIEVEMENTS",
      achievements,
    ].filter((value) => value !== undefined).join("\n");
    await navigator.clipboard.writeText(text);
  };

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[300px_minmax(0,1fr)]">
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <p className="text-xs font-bold uppercase tracking-wide text-brand">AI Resume Maker</p>
        <h2 className="mt-2 text-xl font-bold">Build your resume</h2>
        <p className="mt-2 text-sm leading-6 text-slate-500">Start with your saved profile, edit each section, and improve the wording with AI.</p>
        <div className="mt-5 space-y-1">
          {[
            ["summary", "Professional summary"],
            ["experience", "Experience"],
            ["education", "Education"],
            ["projects", "Projects"],
            ["achievements", "Achievements"],
          ].map(([id, label]) => (
            <button key={id} type="button" onClick={() => setActiveSection(id)} className={`min-h-10 w-full rounded-lg px-3 text-left text-sm font-semibold ${activeSection === id ? "bg-indigo-50 text-brand" : "text-slate-600 hover:bg-slate-50"}`}>{label}</button>
          ))}
        </div>
        <label className="mt-5 block text-xs font-semibold text-slate-600">Section content
          <textarea value={sectionValue} onChange={(event) => setSectionValue(event.target.value)} rows={10} maxLength={12000} className={`${inputClass} mt-1.5 resize-y py-3`} />
        </label>
        <button type="button" disabled={!sectionValue.trim() || aiMutation.isPending} onClick={improveSection} className="mt-3 min-h-11 w-full rounded-lg bg-brand px-4 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50">
          {aiMutation.isPending ? "Improving…" : "Improve this section with AI"}
        </button>
        <ErrorMessage message={aiMutation.error?.message} />
      </section>

      <section className="overflow-hidden rounded-xl border border-slate-200 bg-slate-100 p-3 sm:p-6">
        <div className="mb-4 flex justify-end gap-2">
          <button type="button" onClick={copyResume} className="min-h-10 rounded-lg border border-slate-200 bg-white px-3.5 text-sm font-semibold text-slate-700 hover:border-indigo-200">Copy resume</button>
          <button type="button" onClick={() => window.print()} className="min-h-10 rounded-lg bg-slate-900 px-3.5 text-sm font-semibold text-white hover:bg-brand">Print / Save PDF</button>
        </div>
        <article className="mx-auto min-h-[800px] max-w-[800px] bg-white px-7 py-8 shadow-sm sm:px-12 sm:py-10">
          <header className="border-b-2 border-slate-900 pb-5">
            <h1 className="text-3xl font-bold text-slate-950">{profile?.name || "Your Name"}</h1>
            {profile?.headline && <p className="mt-2 text-base font-semibold text-slate-700">{profile.headline}</p>}
            {profile?.location && <p className="mt-1 text-sm text-slate-500">{profile.location}</p>}
          </header>
          {summary && <ResumeSection title="Professional Summary" text={summary} />}
          {([...(profile?.skills ?? []), ...(profile?.it_skills ?? [])].length > 0) && (
            <ResumeSection title="Skills" text={[...(profile?.skills ?? []), ...(profile?.it_skills ?? [])].join(" • ")} />
          )}
          {experience && <ResumeSection title="Experience" text={experience} />}
          {education && <ResumeSection title="Education" text={education} />}
          {projects && <ResumeSection title="Projects" text={projects} />}
          {achievements && <ResumeSection title="Achievements" text={achievements} />}
        </article>
      </section>
    </div>
  );
}

function ResumeSection({ title, text }: { title: string; text: string }) {
  return (
    <section className="mt-6">
      <h2 className="border-b border-slate-200 pb-1 text-sm font-bold uppercase tracking-wide text-slate-900">{title}</h2>
      <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-700">{text}</p>
    </section>
  );
}

function CandidateProfileEditor({
  profile,
  photoRevision,
  onUploadPhoto,
  onDeletePhoto,
  uploadingPhoto,
  deletingPhoto,
  resume,
  loading,
  error,
  success,
  submitting,
  onSubmit,
  onUploadResume,
  onDeleteResume,
  uploadingResume,
}: {
  profile?: CandidateProfile;
  photoRevision: number;
  onUploadPhoto: (file: File) => void;
  onDeletePhoto: () => void;
  uploadingPhoto: boolean;
  deletingPhoto: boolean;
  resume?: CandidateResume | null;
  loading: boolean;
  error?: string;
  success: boolean;
  submitting: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onUploadResume: (file: File) => void;
  onDeleteResume: () => void;
  uploadingResume: boolean;
}) {
  if (loading) {
    return <p className="text-sm text-slate-500">Loading your profile…</p>;
  }
  return (
    <div>
      <section className="mb-5 flex flex-wrap items-center justify-between gap-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-7">
        <div className="flex items-center gap-4">
          <ProfilePhotoControl
            name={profile?.name || "Your profile"}
            photoUrl={profile?.photo_url}
            revision={photoRevision}
            onUpload={onUploadPhoto}
            onDelete={onDeletePhoto}
            uploading={uploadingPhoto}
            deleting={deletingPhoto}
          />
          <div>
            <p className="text-xl font-bold">{profile?.name || "Your name"}</p>
            <p className="mt-1 text-sm text-slate-600">{profile?.headline || "Add a professional headline"}</p>
            <p className="mt-1 text-sm text-slate-500">{profile?.location || "Add your preferred location"}</p>
          </div>
        </div>
        <div className="w-full max-w-xs">
          <div className="flex items-center justify-between text-sm">
            <span className="font-semibold">Profile completeness</span>
            <span className="font-bold text-green-700">{profile?.profile_completion ?? 8}%</span>
          </div>
          <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-green-500 transition-all" style={{ width: `${profile?.profile_completion ?? 8}%` }} />
          </div>
          <p className="mt-2 text-xs text-slate-500">A complete profile helps recruiters understand your experience.</p>
        </div>
      </section>
      <div className="grid items-start gap-5 xl:grid-cols-[230px_minmax(0,1fr)]">
        <aside className="rounded-xl border border-slate-200 bg-white p-4 xl:sticky xl:top-24">
          <h2 className="px-2 pb-2 text-sm font-bold">Profile sections</h2>
          <nav aria-label="Profile sections" className="flex gap-2 overflow-auto xl:flex-col">
            {[
              ["resume-section", "Resume"],
              ["headline-section", "Resume headline"],
              ["skills-section", "Key skills"],
              ["employment-section", "Employment"],
              ["education-section", "Education"],
              ["it-skills-section", "IT skills"],
              ["projects-section", "Projects"],
              ["summary-section", "Profile summary"],
              ["achievements-section", "Achievements"],
              ["career-section", "Career profile"],
              ["personal-section", "Personal details"],
            ].map(([id, label]) => (
              <a key={id} href={`#${id}`} className="whitespace-nowrap rounded-lg px-2.5 py-2 text-sm text-slate-600 hover:bg-indigo-50 hover:text-brand">
                {label}
              </a>
            ))}
          </nav>
          <div className="mt-4 border-t border-slate-100 pt-4">
            <p className="px-2 text-xs leading-5 text-slate-500">Your resume and profile stay private unless you choose to make your profile visible to recruiters.</p>
          </div>
        </aside>
        <div className="min-w-0 space-y-4">
          <section id="resume-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-bold">Resume</h2>
                <p className="mt-1 text-sm text-slate-500">PDF or DOCX · 5 MB maximum · stored privately</p>
              </div>
              {resume && (
                <button type="button" onClick={onDeleteResume} className="text-sm font-semibold text-red-600 hover:text-red-800">
                  Remove resume
                </button>
              )}
            </div>
            {resume && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-100 bg-slate-50 p-4">
                <div>
                  <p className="font-semibold">{resume.original_filename}</p>
                  <p className="mt-1 text-sm text-slate-500">Uploaded {new Date(resume.uploaded_at).toLocaleDateString()} · {(resume.size_bytes / 1024 / 1024).toFixed(2)} MB</p>
                </div>
                <a href="/api/v1/candidates/me/resume/download" className="text-sm font-semibold text-brand hover:text-indigo-800">Download resume ↓</a>
              </div>
            )}
            <label className="mt-4 flex min-h-28 cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-indigo-300 bg-indigo-50/30 px-4 py-5 text-center hover:bg-indigo-50">
              <span className="font-semibold text-brand">{uploadingResume ? "Uploading…" : resume ? "Replace resume" : "Upload your resume"}</span>
              <span className="mt-1 text-sm text-slate-500">Choose a PDF or DOCX file (maximum 5 MB)</span>
              <input
                type="file"
                accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                disabled={uploadingResume}
                className="sr-only"
                onChange={(event) => {
                  const file = event.currentTarget.files?.[0];
                  if (file) onUploadResume(file);
                  event.currentTarget.value = "";
                }}
              />
            </label>
          </section>

          <form key={profile?.updated_at ?? "new-profile"} className="space-y-4" onSubmit={onSubmit}>
            <section id="headline-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Resume headline</h2>
              <p className="mt-1 text-sm text-slate-500">A brief line that describes your professional profile.</p>
              <div className="mt-4 space-y-4">
                <Field label="Full name" name="name" defaultValue={profile?.name} minLength={2} maxLength={160} required />
                <Field label="Professional headline" name="headline" defaultValue={profile?.headline} placeholder="e.g. Senior Python Engineer with 5 years of experience" maxLength={180} />
              </div>
            </section>
            <section id="skills-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Key skills</h2>
              <label className="mt-3 block text-sm font-medium text-slate-700">Skills <span className="font-normal text-slate-400">(comma-separated)</span>
                <textarea name="skills" defaultValue={profile?.skills.join(", ")} rows={3} maxLength={3200} placeholder="Python, FastAPI, PostgreSQL" className={`${inputClass} py-3`} />
              </label>
            </section>
            <section id="employment-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Employment</h2>
              <p className="mt-1 text-sm text-slate-500">Add roles, employers, dates, and relevant achievements.</p>
              <textarea name="experience_summary" defaultValue={profile?.experience_summary} rows={5} maxLength={5000} placeholder={"Senior Engineer · Example Company · 2022–Present\nDescribe your responsibilities and impact."} className={`${inputClass} py-3`} />
            </section>
            <section id="education-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Education</h2>
              <textarea name="education_summary" defaultValue={profile?.education_summary} rows={4} maxLength={3000} placeholder="Degree, institution, graduation year, and relevant coursework." className={`${inputClass} py-3`} />
            </section>
            <section id="it-skills-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">IT skills</h2>
              <label className="mt-3 block text-sm font-medium text-slate-700">Tools and technologies <span className="font-normal text-slate-400">(comma-separated)</span>
                <textarea name="it_skills" defaultValue={profile?.it_skills.join(", ")} rows={3} maxLength={3200} placeholder="AWS, Docker, Jira, PostgreSQL" className={`${inputClass} py-3`} />
              </label>
            </section>
            <section id="projects-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Projects</h2>
              <textarea name="projects_summary" defaultValue={profile?.projects_summary} rows={4} maxLength={4000} placeholder="Project name, your contribution, technologies, and outcomes." className={`${inputClass} py-3`} />
            </section>
            <section id="summary-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Profile summary</h2>
              <textarea name="summary" defaultValue={profile?.summary} rows={5} maxLength={5000} placeholder="Summarise your experience, strengths, and the work you are looking for." className={`${inputClass} py-3`} />
            </section>
            <section id="achievements-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Achievements</h2>
              <textarea name="achievements_summary" defaultValue={profile?.achievements_summary} rows={3} maxLength={3000} placeholder="Awards, certifications, publications, and measurable accomplishments." className={`${inputClass} py-3`} />
            </section>
            <section id="career-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Career profile</h2>
              <p className="mt-1 text-sm text-slate-500">List target roles, preferred work arrangements, and availability. Do not include confidential information.</p>
              <textarea name="career_preferences" defaultValue={profile?.career_preferences} rows={4} maxLength={2000} placeholder="Target roles: Backend Engineer\nWork mode: Hybrid or remote\nAvailability: 30 days" className={`${inputClass} py-3`} />
            </section>
            <section id="personal-section" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
              <h2 className="text-lg font-bold">Personal details</h2>
              <Field label="Preferred location" name="location" defaultValue={profile?.location} placeholder="e.g. Bengaluru, Remote" maxLength={180} />
              <label className="mt-5 flex items-start gap-3 rounded-lg border border-slate-200 p-4 text-sm">
                <input type="checkbox" name="profile_visible" defaultChecked={profile?.profile_visible} className="mt-0.5 size-4 accent-indigo-600" />
                <span>
                  <span className="font-semibold text-slate-800">Let recruiters find my profile</span>
                  <span className="mt-1 block leading-5 text-slate-500">
                    Your email and phone number are not shown in recruiter search results. You can turn profile visibility off at any time.
                  </span>
                </span>
              </label>
            </section>
            <div className="sticky bottom-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white/95 p-4 shadow-lg backdrop-blur">
              <div className="flex-1"><ErrorMessage message={error} />{success && <p role="status" className="text-sm font-medium text-green-800">Profile saved successfully.</p>}</div>
              <button disabled={submitting} className="min-h-11 rounded-lg bg-brand px-5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">
                {submitting ? "Saving…" : "Save profile"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

function CandidateDirectory({
  profiles,
  search,
  location,
  skill,
  onSearchChange,
  onLocationChange,
  onSkillChange,
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
  loading,
  error,
}: {
  profiles: CandidateProfile[];
  search: string;
  location: string;
  skill: string;
  onSearchChange: (value: string) => void;
  onLocationChange: (value: string) => void;
  onSkillChange: (value: string) => void;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  loading: boolean;
  error?: string;
}) {
  return (
    <section>
      <div className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <h2 className="text-lg font-bold">Find candidates</h2>
        <p className="mt-1 text-sm text-slate-500">Search profiles candidates have chosen to make visible.</p>
        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          <Field label="Name or keywords" aria-label="Search candidates" value={search} onChange={(event) => onSearchChange(event.target.value)} placeholder="Name, headline, experience…" />
          <Field label="Location" aria-label="Filter candidates by location" value={location} onChange={(event) => onLocationChange(event.target.value)} placeholder="Bengaluru" />
          <Field label="Skill" aria-label="Filter candidates by skill" value={skill} onChange={(event) => onSkillChange(event.target.value)} placeholder="Python" />
        </div>
      </div>
      <ErrorMessage message={error} />
      {loading ? (
        <p className="mt-5 text-sm text-slate-500">Searching visible profiles…</p>
      ) : (
        <div className="mt-5 grid gap-4 lg:grid-cols-2">
          {profiles.slice(0, JOBS_PER_PAGE).map((profile) => (
            <article key={profile.candidate_id} className="rounded-xl border border-slate-200 bg-white p-5">
              <div className="flex items-center gap-3">
                <ProfileAvatar name={profile.name} photoUrl={profile.photo_url} />
                <p className="text-lg font-bold">{profile.name}</p>
              </div>
              {profile.headline && <p className="mt-1 font-medium text-indigo-700">{profile.headline}</p>}
              {profile.location && <p className="mt-2 text-sm text-slate-500">{profile.location}</p>}
              {profile.summary && <p className="mt-4 whitespace-pre-line text-sm leading-6 text-slate-600">{profile.summary}</p>}
              {profile.skills.length > 0 && (
                <div className="mt-4 flex flex-wrap gap-2">
                  {profile.skills.map((item) => <span key={item} className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">{item}</span>)}
                </div>
              )}
              {profile.experience_summary && <p className="mt-4 whitespace-pre-line text-sm leading-6 text-slate-600"><span className="font-semibold text-slate-800">Experience:</span> {profile.experience_summary}</p>}
              {profile.education_summary && <p className="mt-3 whitespace-pre-line text-sm leading-6 text-slate-600"><span className="font-semibold text-slate-800">Education:</span> {profile.education_summary}</p>}
            </article>
          ))}
          {!profiles.length && <EmptyState title="No visible profiles found" detail="Try different search terms or check back as candidates opt in to profile discovery." />}
        </div>
      )}
      {!loading && profiles.length > 0 && (
        <JobPagination
          hasPrevious={hasPrevious}
          hasNext={hasNext}
          onPrevious={onPrevious}
          onNext={onNext}
        />
      )}
    </section>
  );
}

function CompanyLogo({ company }: { company: string }) {
  const normalized = company.trim().toLowerCase();
  const fallback = company.trim().slice(0, 2).toUpperCase() || "?";

  if (normalized.includes("amazon")) {
    return (
      <svg role="img" aria-label="Amazon logo" viewBox="0 0 112 40" className="h-9 w-24 shrink-0">
        <text x="3" y="26" fill="#111827" fontFamily="Arial, sans-serif" fontSize="25" fontWeight="700" letterSpacing="-1.5">amazon</text>
        <path d="M25 31c18 9 44 10 63-1" fill="none" stroke="#ff9900" strokeLinecap="round" strokeWidth="2.8" />
        <path d="m83 27 6 2-4 5" fill="none" stroke="#ff9900" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.8" />
      </svg>
    );
  }

  const simpleIcon = normalized.includes("cloudflare")
    ? siCloudflare
    : normalized.includes("coinbase")
      ? siCoinbase
      : normalized.includes("datadog")
        ? siDatadog
        : normalized.includes("stripe")
          ? siStripe
          : null;
  if (simpleIcon) {
    return (
      <span className="inline-flex h-9 shrink-0 items-center gap-1.5" role="img" aria-label={`${company} logo`}>
        <svg viewBox="0 0 24 24" aria-hidden="true" className="h-7 w-7" style={{ color: `#${simpleIcon.hex}` }}>
          <path fill="currentColor" d={simpleIcon.path} />
        </svg>
        <span className="text-sm font-bold tracking-tight" style={{ color: `#${simpleIcon.hex}` }}>{company}</span>
      </span>
    );
  }

  if (normalized.includes("wipro")) {
    return (
      <span className="inline-flex h-9 shrink-0 items-center gap-1.5" role="img" aria-label="Wipro logo">
        <svg viewBox="0 0 24 24" aria-hidden="true" className="h-8 w-8" style={{ color: `#${siWipro.hex}` }}>
          <path fill="currentColor" d={siWipro.path} />
        </svg>
        <span className="text-sm font-bold tracking-tight" style={{ color: `#${siWipro.hex}` }}>Wipro</span>
      </span>
    );
  }

  if (normalized === "ibm" || normalized.includes("ibm ")) {
    return (
      <svg role="img" aria-label="IBM logo" viewBox="0 0 92 40" className="h-9 w-[5.75rem] shrink-0">
        <text x="3" y="30" fill="#1261fe" fontFamily="Georgia, serif" fontSize="32" fontWeight="700" letterSpacing="2">IBM</text>
        <path d="M4 10h83M4 15h83M4 20h83M4 25h83M4 30h83M4 35h83" stroke="white" strokeWidth="1.25" />
      </svg>
    );
  }

  return (
    <span aria-label={`${company} logo`} role="img" className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-xs font-bold text-slate-600">
      {fallback}
    </span>
  );
}

function JobCard({ job, onApply }: { job: Job; onApply: () => void }) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  return (
    <article className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-md sm:p-6">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 items-center gap-3">
          <CompanyLogo company={job.company} />
          <div className="min-w-0">
          <h3 className="text-lg font-bold">{job.title}</h3>
          <p className="mt-1 text-sm font-semibold text-slate-600">{job.company}</p>
          </div>
        </div>
        <span className="rounded-full bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700">{job.employment_type}</span>
      </div>
      {job.job_category !== "Other" && <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-indigo-600">{job.job_category}</p>}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-500">
        <span>{job.location}</span>
        {job.experience_requirements && <span>{job.experience_requirements} experience</span>}
      </div>
      <p className={`mt-4 whitespace-pre-line text-sm leading-6 text-slate-600 ${detailsOpen ? "" : "line-clamp-3"}`}>{job.description}</p>
      <button
        type="button"
        aria-expanded={detailsOpen}
        onClick={() => setDetailsOpen((open) => !open)}
        className="mt-2 w-fit text-sm font-semibold text-brand hover:text-indigo-800"
      >
        {detailsOpen ? "Show less" : "View full job details"}
      </button>
      {job.required_skills.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2" aria-label="Required skills">
          {job.required_skills.map((skill) => (
            <span key={skill} className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">{skill}</span>
          ))}
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
        <button onClick={onApply} className="min-h-10 rounded-lg bg-brand px-4 text-sm font-semibold text-white hover:bg-indigo-700">Apply in HireSphere</button>
        {job.original_url && <a href={job.original_url} target="_blank" rel="noopener noreferrer" className="text-sm font-semibold text-brand hover:text-indigo-800">View official job post ↗</a>}
      </div>
    </article>
  );
}

function JobPagination({
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
}: {
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
}) {
  if (!hasPrevious && !hasNext) return null;
  return (
    <nav aria-label="Job listing pages" className="mt-6 flex items-center justify-between">
      <button
        type="button"
        disabled={!hasPrevious}
        onClick={onPrevious}
        className="min-h-10 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-700 hover:bg-white disabled:cursor-not-allowed disabled:opacity-40"
      >
        Previous
      </button>
      <button
        type="button"
        disabled={!hasNext}
        onClick={onNext}
        className="min-h-10 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-700 hover:bg-white disabled:cursor-not-allowed disabled:opacity-40"
      >
        Next
      </button>
    </nav>
  );
}

function CandidateJobs({
  jobs,
  applications,
  search,
  setSearch,
  hasPrevious,
  hasNext,
  onPrevious,
  onNext,
  selectedJob,
  setSelectedJob,
  coverLetter,
  setCoverLetter,
  onApply,
  error,
  submitting,
  resume,
  onUploadResume,
  uploadingResume,
  attachResume,
  setAttachResume,
}: {
  jobs: Job[];
  applications: Application[];
  search: string;
  setSearch: (search: string) => void;
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  selectedJob: Job | null;
  setSelectedJob: (job: Job | null) => void;
  coverLetter: string;
  setCoverLetter: (letter: string) => void;
  onApply: () => void;
  error?: string;
  submitting: boolean;
  resume?: CandidateResume | null;
  onUploadResume: (file: File) => void;
  uploadingResume: boolean;
  attachResume: boolean;
  setAttachResume: (attach: boolean) => void;
}) {
  const appliedIds = new Set(applications.map((application) => application.job_id));
  useEffect(() => setAttachResume(false), [selectedJob?.id, setAttachResume]);
  return (
    <div>
      <div className="mb-5 flex flex-col gap-3 sm:flex-row">
        <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search role, company, location, or category…" aria-label="Search jobs" className={`${inputClass} mt-0 flex-1`} />
        <p className="self-center text-sm text-slate-500">Showing {jobs.length} open role{jobs.length === 1 ? "" : "s"}</p>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        {jobs.map((job) => (
          <JobCard key={job.id} job={job} onApply={() => setSelectedJob(job)} />
        ))}
        {!jobs.length && <EmptyState title="No matching roles" detail="Try another search or check back later." />}
      </div>
      <JobPagination
        hasPrevious={hasPrevious}
        hasNext={hasNext}
        onPrevious={onPrevious}
        onNext={onNext}
      />
      {selectedJob && (
        <div className="fixed inset-0 z-20 flex items-end justify-center bg-slate-950/30 p-3 sm:items-center" onClick={() => setSelectedJob(null)}>
          <section role="dialog" aria-modal="true" aria-labelledby="apply-title" onClick={(event) => event.stopPropagation()} className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl">
            <div className="flex items-start justify-between gap-3">
              <div><h2 id="apply-title" className="text-xl font-bold">Apply for {selectedJob.title}</h2><p className="mt-1 text-sm text-slate-500">{selectedJob.company} · {selectedJob.location}</p></div>
              <button onClick={() => setSelectedJob(null)} aria-label="Close application dialog" className="rounded-lg px-2 py-1 text-slate-500 hover:bg-slate-100">✕</button>
            </div>
            {appliedIds.has(selectedJob.id) ? (
              <div className="mt-5 rounded-lg bg-green-50 p-4 text-sm text-green-800">You have already applied for this role. Track its progress in My applications.</div>
            ) : (
              <>
                <label className="mt-5 block text-sm font-medium text-slate-700">Cover letter <span className="font-normal text-slate-400">(optional)</span>
                  <textarea rows={5} maxLength={5000} value={coverLetter} onChange={(event) => setCoverLetter(event.target.value)} placeholder="Tell the hiring team what interests you about this role." className={`${inputClass} py-3`} />
                </label>
                <p className="mt-1 text-right text-xs text-slate-400">{coverLetter.length}/5000</p>
                <section className="mt-4 rounded-lg border border-slate-200 p-4">
                  <h3 className="text-sm font-semibold">Resume</h3>
                  {resume ? (
                    <>
                      <p className="mt-1 text-sm text-slate-600">Saved resume: {resume.original_filename}</p>
                      <label className="mt-3 flex items-start gap-2.5 text-sm text-slate-700">
                        <input
                          type="checkbox"
                          checked={attachResume}
                          onChange={(event) => setAttachResume(event.target.checked)}
                          className="mt-0.5 size-4 accent-indigo-600"
                        />
                        <span>Attach this resume to my application and share it with this employer.</span>
                      </label>
                    </>
                  ) : (
                    <p className="mt-1 text-sm text-slate-500">Upload a PDF or DOCX resume to include it with your application.</p>
                  )}
                  <label className="mt-3 inline-flex min-h-10 cursor-pointer items-center rounded-lg border border-indigo-200 px-3.5 text-sm font-semibold text-brand hover:bg-indigo-50">
                    {uploadingResume ? "Uploading…" : resume ? "Upload a different resume" : "Upload resume"}
                    <input
                      type="file"
                      accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                      disabled={uploadingResume || submitting}
                      className="sr-only"
                      onChange={(event) => {
                        const file = event.currentTarget.files?.[0];
                        event.currentTarget.value = "";
                        if (file) onUploadResume(file);
                      }}
                    />
                  </label>
                  <p className="mt-2 text-xs text-slate-500">PDF/DOCX, maximum 5 MB. Your resume is only sent when you select the checkbox.</p>
                </section>
                <ErrorMessage message={error} />
                <button disabled={submitting || uploadingResume} onClick={onApply} className="mt-4 min-h-11 w-full rounded-lg bg-brand px-4 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">{submitting ? "Submitting…" : "Submit application"}</button>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function RecruiterJobs({
  jobs,
  onSubmit,
  editingJob,
  onEdit,
  onCancelEdit,
  error,
  success,
  submitting,
  onClose,
  onReopen,
  canReopen,
  closeError,
}: {
  jobs: Job[];
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  editingJob: Job | null;
  onEdit: (job: Job) => void;
  onCancelEdit: () => void;
  error?: string;
  success: boolean;
  submitting: boolean;
  onClose: (id: string) => void;
  onReopen: (id: string) => void;
  canReopen: boolean;
  closeError?: string;
}) {
  const [jobSearch, setJobSearch] = useState("");
  const [page, setPage] = useState(0);
  const filteredJobs = jobs.filter((job) => {
    const term = jobSearch.trim().toLowerCase();
    return !term || [job.title, job.company, job.location, job.job_category].some((value) =>
      value.toLowerCase().includes(term),
    );
  });
  const pageCount = Math.ceil(filteredJobs.length / JOBS_PER_PAGE);
  const managedJobs = filteredJobs.slice(page * JOBS_PER_PAGE, (page + 1) * JOBS_PER_PAGE);

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[0.85fr_1.15fr]">
      <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <h2 className="text-lg font-bold">{editingJob ? "Edit job" : "Publish a job"}</h2>
        <p className="mt-1 text-sm leading-6 text-slate-500">{editingJob ? "Save changes to update this job listing." : "Published roles appear in the candidate job board immediately."}</p>
        <form key={editingJob?.id ?? "new-job"} className="mt-5 space-y-4" onSubmit={onSubmit}>
          <Field label="Job title" name="title" defaultValue={editingJob?.title} placeholder="e.g. Senior Python Engineer" minLength={3} maxLength={180} required />
          <Field label="Company" name="company" defaultValue={editingJob?.company} placeholder="Your organisation" minLength={2} maxLength={180} required />
          <Field label="Job category" name="job_category" defaultValue={editingJob?.job_category ?? "Other"} placeholder="Engineering, Sales, Operations…" minLength={2} maxLength={120} required />
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
            <Field label="Location" name="location" defaultValue={editingJob?.location} placeholder="Remote, New York…" minLength={2} maxLength={180} required />
            <label className="block text-sm font-medium text-slate-700">Employment type
              <select name="employment_type" required defaultValue={editingJob?.employment_type ?? "Not specified"} className={inputClass}>
                <option>Not specified</option><option>Full-time</option><option>Part-time</option><option>Contract</option><option>Internship</option>
              </select>
            </label>
          </div>
          <Field label="Experience requirements (optional)" name="experience_requirements" defaultValue={editingJob?.experience_requirements ?? ""} placeholder="e.g. 2–5 years" maxLength={180} />
          <Field label="Official job URL (optional)" name="original_url" type="url" defaultValue={editingJob?.original_url ?? ""} placeholder="https://careers.example.com/jobs/123" maxLength={2048} />
          <label className="block text-sm font-medium text-slate-700">Required skills <span className="font-normal text-slate-400">(comma-separated)</span>
            <textarea name="required_skills" rows={3} maxLength={2400} defaultValue={editingJob?.required_skills.join(", ") ?? ""} placeholder="React, TypeScript, accessibility" className={`${inputClass} py-3`} />
          </label>
          <label className="block text-sm font-medium text-slate-700">Job description
            <textarea name="description" rows={6} minLength={30} maxLength={12000} required defaultValue={editingJob?.description} placeholder="Describe the role, responsibilities, and qualifications." className={`${inputClass} py-3`} />
          </label>
          <ErrorMessage message={error} />
          {success && <p role="status" className="rounded-lg bg-green-50 px-3.5 py-3 text-sm text-green-800">{editingJob ? "Job details updated." : "Your job is published and visible to candidates."}</p>}
          <button disabled={submitting} className="min-h-11 w-full rounded-lg bg-brand px-4 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">{submitting ? "Saving…" : editingJob ? "Save changes" : "Publish job"}</button>
          {editingJob && <button type="button" onClick={onCancelEdit} className="min-h-10 w-full rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-600 hover:bg-slate-50">Cancel editing</button>}
        </form>
      </section>
      <section className="rounded-xl border border-slate-200 bg-white p-5 sm:p-6">
        <div className="flex items-center justify-between"><div><h2 className="text-lg font-bold">Managed roles</h2><p className="mt-1 text-sm text-slate-500">Search and manage jobs available within your access</p></div><span className="rounded-full bg-indigo-50 px-3 py-1 text-sm font-semibold text-brand">{filteredJobs.length}</span></div>
        <input
          value={jobSearch}
          onChange={(event) => {
            setJobSearch(event.target.value);
            setPage(0);
          }}
          placeholder="Search title, company, location, or category"
          aria-label="Search managed jobs"
          className={inputClass}
        />
        <p className="mt-3 text-xs text-slate-500">
          {filteredJobs.length
            ? `Showing ${page * JOBS_PER_PAGE + 1}–${Math.min((page + 1) * JOBS_PER_PAGE, filteredJobs.length)} of ${filteredJobs.length}`
            : "No matching jobs"}
        </p>
        <div className="mt-5 space-y-3">
          <ErrorMessage message={closeError} />
          {managedJobs.map((job) => (
            <article key={job.id} className="rounded-lg border border-slate-100 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3"><div className="flex items-center gap-3"><CompanyLogo company={job.company} /><div><h3 className="font-semibold">{job.title}</h3><p className="mt-1 text-sm text-slate-500">{job.company} · {job.location}</p></div></div><div className="flex items-center gap-2"><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${job.status === "open" ? "bg-green-50 text-green-700" : "bg-slate-100 text-slate-600"}`}>{job.status === "open" ? "Open" : "Closed"}</span>{job.status === "open" ? <button onClick={() => onClose(job.id)} className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:border-red-200 hover:text-red-700">Close job</button> : canReopen ? <button onClick={() => onReopen(job.id)} className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:border-green-200 hover:text-green-700">Reopen job</button> : null}<button onClick={() => onEdit(job)} className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:border-indigo-200 hover:text-brand">Edit</button></div></div>
              {job.job_category !== "Other" && <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-indigo-600">{job.job_category}</p>}
              <p className="mt-3 line-clamp-2 whitespace-pre-line text-sm leading-6 text-slate-600">{job.description}</p>
              {job.experience_requirements && <p className="mt-2 text-xs font-medium text-slate-500">Experience: {job.experience_requirements}</p>}
              {!!job.required_skills.length && <div className="mt-3 flex flex-wrap gap-1.5">{job.required_skills.map((skill) => <span key={skill} className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-600">{skill}</span>)}</div>}
              {job.original_url && <a href={job.original_url} target="_blank" rel="noopener noreferrer" className="mt-3 inline-block text-xs font-semibold text-brand hover:text-indigo-800">View official job post ↗</a>}
            </article>
          ))}
          {!filteredJobs.length && <EmptyState title={jobs.length ? "No matching jobs" : "No jobs published"} detail={jobs.length ? "Try a different title, company, location, or category." : "Publish your first role to start receiving applications."} />}
        </div>
        <JobPagination
          hasPrevious={page > 0}
          hasNext={page + 1 < pageCount}
          onPrevious={() => setPage((current) => Math.max(0, current - 1))}
          onNext={() => setPage((current) => Math.min(pageCount - 1, current + 1))}
        />
      </section>
    </div>
  );
}

function ApplicationsView({
  applications,
  recruiter,
  onUpdate,
  onWithdraw,
  error,
}: {
  applications: Application[];
  recruiter: boolean;
  onUpdate: (id: string, stage: ApplicationStatus) => void;
  onWithdraw: (id: string) => void;
  error?: string;
}) {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<ApplicationStatus | "all">("all");
  const [jobFilter, setJobFilter] = useState("all");
  const [sortNewest, setSortNewest] = useState(true);

  const jobOptions = useMemo(
    () => Array.from(new Map(applications.map((application) => [application.job.id, application.job])).values()),
    [applications],
  );

  const filteredApplications = useMemo(() => {
    const term = search.trim().toLowerCase();
    return applications
      .filter((application) => statusFilter === "all" || application.status === statusFilter)
      .filter((application) => jobFilter === "all" || application.job_id === jobFilter)
      .filter((application) => {
        if (!term) return true;
        return [
          application.job.title,
          application.job.company,
          application.job.location,
          application.candidate_name,
          application.candidate_email,
          application.cover_letter,
        ].some((value) => value?.toLowerCase().includes(term));
      })
      .sort((left, right) => {
        const difference = new Date(right.created_at).getTime() - new Date(left.created_at).getTime();
        return sortNewest ? difference : -difference;
      });
  }, [applications, jobFilter, search, sortNewest, statusFilter]);

  const activeCount = applications.filter((application) =>
    ["applied", "under_review", "screening", "interview"].includes(application.status),
  ).length;
  const interviewCount = applications.filter((application) => application.status === "interview").length;
  const offerCount = applications.filter((application) => ["offer", "hired"].includes(application.status)).length;

  const exportApplications = () => {
    const escapeCsv = (value: unknown) => `"${String(value ?? "").replaceAll('"', '""')}"`;
    const rows = [
      ["Candidate", "Email", "Job", "Company", "Location", "Status", "Applied"],
      ...filteredApplications.map((application) => [
        application.candidate_name ?? "",
        application.candidate_email ?? "",
        application.job.title,
        application.job.company,
        application.job.location,
        statusLabels[application.status],
        new Date(application.created_at).toLocaleDateString(),
      ]),
    ];
    const csv = rows.map((row) => row.map(escapeCsv).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "hiresphere-applications.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="rounded-xl border border-slate-200 bg-white">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-5 sm:px-6">
        <div><h2 className="text-lg font-bold">{recruiter ? "Applicant pipeline" : "Your applications"}</h2><p className="mt-1 text-sm text-slate-500">{applications.length} record{applications.length === 1 ? "" : "s"} · Status changes are visible to candidates</p></div>
        {recruiter && <button type="button" onClick={exportApplications} disabled={!filteredApplications.length} className="min-h-10 rounded-lg border border-slate-200 px-3.5 text-sm font-semibold text-slate-700 hover:border-indigo-200 hover:text-brand disabled:cursor-not-allowed disabled:opacity-50">Export CSV</button>}
      </div>
      {recruiter && (
        <div className="grid grid-cols-2 border-b border-slate-100 sm:grid-cols-4">
          {[
            ["All applicants", applications.length],
            ["Active", activeCount],
            ["Interviews", interviewCount],
            ["Offers / hired", offerCount],
          ].map(([label, value], index) => (
            <div key={String(label)} className={`px-4 py-4 sm:px-6 ${index > 0 ? "border-l border-slate-100" : ""}`}>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
            </div>
          ))}
        </div>
      )}
      <div className="p-5 sm:p-6">
        <ErrorMessage message={error} />
        {applications.length ? (
          <>
            {recruiter && (
              <div className="mb-5 grid gap-3 md:grid-cols-[1fr_180px_220px]">
                <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search candidate, job, company…" aria-label="Search applicants" className={`${inputClass} mt-0`} />
                <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as ApplicationStatus | "all")} aria-label="Filter by stage" className={`${inputClass} mt-0`}>
                  <option value="all">All stages</option>
                  {Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                </select>
                <select value={jobFilter} onChange={(event) => setJobFilter(event.target.value)} aria-label="Filter by job" className={`${inputClass} mt-0`}>
                  <option value="all">All jobs</option>
                  {jobOptions.map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}
                </select>
              </div>
            )}
            <div className="mb-3 flex items-center justify-between gap-3">
              <p className="text-sm text-slate-500">{filteredApplications.length} result{filteredApplications.length === 1 ? "" : "s"}</p>
              {recruiter && <button type="button" onClick={() => setSortNewest((current) => !current)} className="text-sm font-semibold text-slate-600 hover:text-brand">{sortNewest ? "Newest first" : "Oldest first"}</button>}
            </div>
            {filteredApplications.length ? (
              <div className="space-y-3">
                {filteredApplications.map((application) => (
                  <article key={application.id} className="rounded-xl border border-slate-200 p-4 sm:p-5">
                    <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-3"><h3 className="font-bold">{application.job.title}</h3><StatusBadge status={application.status} /></div>
                        <p className="mt-1.5 text-sm text-slate-500">{application.job.company} · {application.job.location}</p>
                        {recruiter && <p className="mt-2 text-sm text-slate-700">{application.candidate_name} <span className="text-slate-400">· {application.candidate_email}</span></p>}
                        <p className="mt-2 text-xs text-slate-400">Applied {new Date(application.created_at).toLocaleDateString()}</p>
                        {application.cover_letter && <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm leading-6 text-slate-600">{application.cover_letter}</p>}
                        {application.resume_filename && (
                          <a href={`/api/v1/applications/${application.id}/resume`} className="mt-3 inline-flex items-center gap-2 text-sm font-semibold text-brand hover:text-indigo-800">Download attached resume: {application.resume_filename} ↓</a>
                        )}
                        <ol aria-label="Application status history" className="mt-3 flex flex-wrap gap-x-4 gap-y-1">
                          {application.history.map((entry, index) => (
                            <li key={`${entry.status}-${entry.created_at}-${index}`} className="text-xs text-slate-500">
                              <span className="font-medium text-slate-700">{statusLabels[entry.status]}</span>{" · "}{new Date(entry.created_at).toLocaleDateString()}
                            </li>
                          ))}
                        </ol>
                      </div>
                      {recruiter && nextStages[application.status]?.length ? (
                        <label className="shrink-0 text-xs font-medium text-slate-500">Move stage
                          <select aria-label={`Update stage for ${application.job.title}`} value="" onChange={(event) => { if (event.target.value) onUpdate(application.id, event.target.value as ApplicationStatus); }} className={`${inputClass} mt-1 min-w-44`}>
                            <option value="" disabled>Choose next stage</option>
                            {nextStages[application.status]?.map((stage) => <option key={stage} value={stage}>{statusLabels[stage]}</option>)}
                          </select>
                        </label>
                      ) : !recruiter && ["applied", "under_review", "screening", "interview"].includes(application.status) ? (
                        <button onClick={() => onWithdraw(application.id)} className="self-start rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 hover:border-red-200 hover:text-red-700">Withdraw</button>
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>
            ) : <EmptyState title="No matching applicants" detail="Adjust the search or filters to broaden the results." />}
          </>
        ) : (
          <EmptyState title={recruiter ? "No applicants yet" : "No applications yet"} detail={recruiter ? "Applications appear here as candidates apply to your open jobs." : "Browse open jobs and submit an application to get started."} />
        )}
      </div>
    </section>
  );
}

function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-200 px-5 py-10 text-center">
      <div className="mx-auto grid size-10 place-items-center rounded-full bg-slate-100 text-lg text-slate-500">↗</div>
      <h3 className="mt-3 text-sm font-semibold">{title}</h3>
      <p className="mx-auto mt-1 max-w-sm text-sm leading-6 text-slate-500">{detail}</p>
    </div>
  );
}
