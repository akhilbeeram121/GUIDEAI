import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Building2, CalendarDays, CheckCircle2, ExternalLink, MapPin, Search, ShieldCheck, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { RequirementsSection } from "@/components/sections/RequirementsSection";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { date } from "@/lib/format";
import { APPLICABILITY } from "@/lib/labels";
import { useBusinessContext } from "./BusinessLayout";

interface SearchResult {
  matches: { passage_id: string; score: number; heading: string; text: string; entry_name: string; jurisdiction: string; source_title: string; source_url: string; official_url: string; reviewed_at: string; is_stale: boolean }[];
  coverage_gap: boolean;
  message: string;
  searched_passages: number;
}

interface ComplianceRuleItem {
  requirement_id: string;
  name: string;
  status: string;
  reason: string;
  conditions: string[];
  missing_information: string[];
  documents: string[];
  fee: { status: string; amount: number | null; minimum: number | null; maximum: number | null; currency: string; notes: string; source_url: string };
  typical_time: { status: string; minimum_days: number | null; maximum_days: number | null; notes: string; source_url: string };
  steps: string[];
  official_url: string;
  source_title: string;
  verified_at: string;
  next_action: string;
  warnings: string[];
  progress: {
    status: "not_started" | "in_progress" | "submitted" | "completed" | "blocked" | "not_applicable";
    notes: string;
    document_checklist: Record<string, boolean>;
    started_at: string | null;
    submitted_at: string | null;
    completed_at: string | null;
    last_verified_at: string | null;
    needs_review: boolean;
    updated_at: string | null;
  };
}

interface SupportCentreItem {
  centre_id: string;
  name: string;
  organisation_type: string;
  address: string;
  city: string;
  district: string;
  state: string;
  services: string[];
  relevance_reason: string;
  distance_km: number | null;
  official_url: string;
  source_title: string;
  contact_url: string;
  verified_at: string;
  warnings: string[];
}

interface ComplianceResponse {
  business_type: string;
  supported_business_types: { key: string; label: string }[];
  summary: { total: number; completed: number; in_progress: number; submitted: number; blocked: number; not_started: number; completion_pct: number };
  items: ComplianceRuleItem[];
  support_centres: SupportCentreItem[];
  disclaimer: string;
}

const PROGRESS_BADGE: Record<string, { label: string; tone: "neutral" | "info" | "warning" | "success" | "danger" }> = {
  not_started: { label: "Not started", tone: "neutral" },
  in_progress: { label: "In progress", tone: "info" },
  submitted: { label: "Submitted", tone: "warning" },
  completed: { label: "Completed", tone: "success" },
  blocked: { label: "Blocked", tone: "danger" },
  not_applicable: { label: "Not applicable", tone: "neutral" },
};

const ORG_TYPE_LABELS: Record<string, string> = {
  district_industries_centre: "District Industries Centre",
  msme_office: "MSME Office",
  incubator: "Incubator",
  entrepreneurship_centre: "Entrepreneurship Centre",
};

export default function Requirements() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const [selectedType, setSelectedType] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});

  const data = useQuery({ queryKey: keys.requirements(business.id), queryFn: () => api<any>(`/businesses/${business.id}/requirements/`) });
  const compliance = useQuery({
    queryKey: keys.compliance(business.id, selectedType || undefined),
    queryFn: () => api<ComplianceResponse>(`/businesses/${business.id}/compliance/${selectedType ? `?business_type=${encodeURIComponent(selectedType)}` : ""}`),
  });

  const updateChecklist = useMutation({
    mutationFn: ({ requirementId, body }: { requirementId: string; body: Record<string, unknown> }) =>
      api<ComplianceRuleItem>(`/businesses/${business.id}/compliance/${requirementId}/`, { method: "PATCH", body }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", business.id, "compliance"] });
      toast.success("Checklist updated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const canonical = business.profile.canonical;
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const params = new URLSearchParams({ q: submitted, activity: canonical?.classification?.activity?.primary ?? "", state: canonical?.location?.state ?? "", country: canonical?.location?.country ?? "India" });
  const search = useQuery({
    queryKey: ["library-search", business.id, submitted],
    queryFn: () => api<SearchResult>(`/requirements-library/search/?${params.toString()}`),
    enabled: submitted.length >= 2,
  });

  const items = (compliance.data?.items ?? []).filter((item) => statusFilter === "all" || item.status === statusFilter);
  const summary = compliance.data?.summary;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Compliance Checklist & Support"
        title="Licences & requirements"
        description="Deterministic compliance checklist with official sources, document tracking, fees, processing times, and nearby MSME support centres."
        actions={
          <Button asChild variant="outline">
            <Link to={`/app/b/${business.id}/analysis`}>Re-check requirements</Link>
          </Button>
        }
      />

      {/* R3 Deterministic Compliance Checklist */}
      <Card>
        <CardHeader>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="size-5" aria-hidden="true" /> Compliance Checklist
              </CardTitle>
              <CardDescription>
                {summary ? `${summary.completed} of ${summary.total} applicable items completed (${summary.completion_pct}%) · ${summary.in_progress} in progress · ${summary.blocked} blocked` : "Loading checklist summary…"}
              </CardDescription>
            </div>
            <div className="flex flex-wrap gap-2">
              <label className="sr-only" htmlFor="compliance-business-type">Business type</label>
              <select
                id="compliance-business-type"
                aria-label="Business type"
                className="max-w-full rounded-md border border-border bg-background px-3 py-1.5 text-sm"
                value={selectedType || compliance.data?.business_type || ""}
                onChange={(e) => setSelectedType(e.target.value)}
              >
                {(compliance.data?.supported_business_types ?? []).map((bt) => (
                  <option key={bt.key} value={bt.key}>{bt.label}</option>
                ))}
              </select>
              <label className="sr-only" htmlFor="compliance-status-filter">Filter by status</label>
              <select
                id="compliance-status-filter"
                aria-label="Filter by status"
                className="rounded-md border border-border bg-background px-3 py-1.5 text-sm"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="all">All statuses</option>
                <option value="mandatory">Mandatory</option>
                <option value="needs_confirmation">Needs confirmation</option>
                <option value="conditional">Conditional</option>
                <option value="recommended">Recommended</option>
                <option value="not_applicable">Not applicable</option>
              </select>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {compliance.isLoading ? (
            <LoadingBlock rows={3} />
          ) : compliance.error ? (
            <ErrorState error={compliance.error} onRetry={() => compliance.refetch()} />
          ) : !items.length ? (
            <EmptyState title="No requirements match this filter" description="Change the status filter or business type above." />
          ) : (
            <>
              <Callout tone="info" title="General guidance, not a legal determination">
                {compliance.data?.disclaimer}
              </Callout>
              <div className="grid gap-4">
                {items.map((item) => {
                  const appMeta = APPLICABILITY[item.status] ?? { label: item.status, tone: "neutral" as const };
                  const progMeta = PROGRESS_BADGE[item.progress.status] ?? PROGRESS_BADGE.not_started;
                  const noteValue = noteDrafts[item.requirement_id] ?? item.progress.notes;
                  return (
                    <Card key={item.requirement_id} className="min-w-0 p-4" data-compliance-id={item.requirement_id}>
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0">
                          <h3 className="break-words font-semibold text-navy">{item.name}</h3>
                          <p className="mt-1 break-words text-sm">{item.reason}</p>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          <Badge tone={appMeta.tone}>{appMeta.label}</Badge>
                          <Badge tone={progMeta.tone}>{progMeta.label}</Badge>
                          {item.progress.needs_review ? (
                            <Badge tone="warning">
                              <TriangleAlert aria-hidden="true" /> Rule updated — review
                            </Badge>
                          ) : null}
                        </div>
                      </div>

                      {item.missing_information?.length ? (
                        <div className="mt-2 rounded-md border border-[#f5d9b3] bg-[#fff8ee] p-2 text-xs text-[#7a4300]">
                          <strong>Missing information:</strong> {item.missing_information.join(", ")}
                        </div>
                      ) : null}

                      <div className="mt-3 grid gap-2 rounded-lg bg-[#f6f4ef] p-3 text-xs sm:grid-cols-2">
                        <div>
                          <span className="font-semibold text-navy">Fee: </span>
                          <span>{item.fee?.notes || "Confirm with the relevant authority."}</span>
                        </div>
                        <div>
                          <span className="font-semibold text-navy">Typical time: </span>
                          <span>{item.typical_time?.notes || "Typical time not verified."}</span>
                        </div>
                      </div>

                      {item.documents?.length ? (
                        <div className="mt-3">
                          <p className="text-xs font-semibold text-navy">Required documents</p>
                          <ul className="mt-1 space-y-1">
                            {item.documents.map((doc) => {
                              const checked = Boolean(item.progress.document_checklist?.[doc]);
                              return (
                                <li key={doc} className="flex items-start gap-2 text-sm">
                                  <input
                                    type="checkbox"
                                    className="mt-1"
                                    checked={checked}
                                    aria-label={`Document collected: ${doc}`}
                                    onChange={(e) =>
                                      updateChecklist.mutate({
                                        requirementId: item.requirement_id,
                                        body: { document_checklist: { [doc]: e.target.checked } },
                                      })
                                    }
                                  />
                                  <span className={checked ? "line-through text-muted-foreground" : ""}>{doc}</span>
                                </li>
                              );
                            })}
                          </ul>
                        </div>
                      ) : null}

                      {(item.conditions?.length || item.steps?.length) ? (
                        <details className="mt-3 text-sm">
                          <summary className="cursor-pointer font-medium text-navy">Conditions & steps to apply</summary>
                          {item.conditions?.length ? (
                            <ul className="mt-1 list-inside list-disc space-y-1 text-muted-foreground">
                              {item.conditions.map((c, idx) => (
                                <li key={idx}>{c}</li>
                              ))}
                            </ul>
                          ) : null}
                          {item.steps?.length ? (
                            <ol className="mt-2 list-inside list-decimal space-y-1 text-muted-foreground">
                              {item.steps.map((s, idx) => (
                                <li key={idx}>{s}</li>
                              ))}
                            </ol>
                          ) : null}
                        </details>
                      ) : null}

                      <p className="mt-3 text-sm font-medium">Next action: {item.next_action}</p>

                      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-border pt-3">
                        <label className="text-xs font-medium text-muted-foreground" htmlFor={`status-${item.requirement_id}`}>
                          Progress:
                        </label>
                        <select
                          id={`status-${item.requirement_id}`}
                          className="rounded-md border border-border bg-background px-2 py-1 text-xs"
                          value={item.progress.status}
                          onChange={(e) =>
                            updateChecklist.mutate({
                              requirementId: item.requirement_id,
                              body: { status: e.target.value },
                            })
                          }
                        >
                          <option value="not_started">Not started</option>
                          <option value="in_progress">In progress</option>
                          <option value="submitted">Submitted</option>
                          <option value="completed">Completed</option>
                          <option value="blocked">Blocked</option>
                          <option value="not_applicable">Not applicable</option>
                        </select>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => updateChecklist.mutate({ requirementId: item.requirement_id, body: { status: "in_progress" } })}
                        >
                          Mark in progress
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => updateChecklist.mutate({ requirementId: item.requirement_id, body: { status: "completed" } })}
                        >
                          <CheckCircle2 className="mr-1 size-3.5" aria-hidden="true" /> Complete
                        </Button>
                      </div>

                      <div className="mt-2 flex flex-col gap-2 sm:flex-row">
                        <Input
                          value={noteValue}
                          onChange={(e) => setNoteDrafts((prev) => ({ ...prev, [item.requirement_id]: e.target.value }))}
                          placeholder="Add a note (e.g. application reference or blocker)..."
                          aria-label={`Notes for ${item.name}`}
                          className="text-xs"
                        />
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            updateChecklist.mutate({
                              requirementId: item.requirement_id,
                              body: { notes: noteValue },
                            })
                          }
                        >
                          Save note
                        </Button>
                      </div>

                      <div className="mt-3 flex flex-col gap-1 border-t border-border pt-2 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
                        <a href={item.official_url} target="_blank" rel="noopener noreferrer" className="inline-flex min-w-0 max-w-full items-center gap-1 break-words font-medium text-primary hover:underline">
                          <span className="break-words">Official source: {item.source_title}</span> <ExternalLink className="size-3 shrink-0" aria-hidden="true" />
                        </a>
                        <span className="inline-flex items-center gap-1">
                          <CalendarDays className="size-3" aria-hidden="true" /> Verified {date(item.verified_at)}
                        </span>
                      </div>
                    </Card>
                  );
                })}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* Nearby Support Centres */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Building2 className="size-5" aria-hidden="true" /> Nearby incubators, DICs & MSME support centres
          </CardTitle>
          <CardDescription>
            Curated from official government and entrepreneurship-support directories. Acceptance or scheme approval is never guaranteed.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {compliance.isLoading ? (
            <LoadingBlock rows={2} />
          ) : !compliance.data?.support_centres?.length ? (
            <EmptyState title="No support centres matched" description="Add your city and state in your business profile to see nearby centres." />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {compliance.data.support_centres.map((centre) => (
                <Card key={centre.centre_id} className="min-w-0 p-4" data-centre-id={centre.centre_id}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="break-words font-semibold text-navy">{centre.name}</p>
                      <p className="break-words text-xs text-muted-foreground">{centre.address}</p>
                    </div>
                    <Badge tone="info">{ORG_TYPE_LABELS[centre.organisation_type] ?? centre.organisation_type}</Badge>
                  </div>
                  <p className="mt-2 flex items-center gap-1 text-xs font-medium text-navy">
                    <MapPin className="size-3.5" aria-hidden="true" />
                    {centre.relevance_reason}
                    {centre.distance_km !== null ? ` · ~${centre.distance_km} km` : ""}
                  </p>
                  <ul className="mt-2 list-inside list-disc space-y-0.5 text-xs text-muted-foreground">
                    {centre.services.map((svc, idx) => (
                      <li key={idx}>{svc}</li>
                    ))}
                  </ul>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2 text-xs text-muted-foreground">
                    <a href={centre.official_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                      {centre.source_title} <ExternalLink className="size-3" aria-hidden="true" />
                    </a>
                    <span>Verified {date(centre.verified_at)}</span>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Existing Agent Output */}
      {data.isLoading ? <LoadingBlock /> : data.error ? <ErrorState error={data.error} onRetry={() => data.refetch()} /> : data.data?.available ? <RequirementsSection data={data.data} module={{ status: data.data.status }} /> : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BookOpen className="size-5" aria-hidden="true" /> Search the reviewed library
          </CardTitle>
          <CardDescription>
            Searches reviewed official passages for {canonical?.classification?.activity?.primary ?? "your activity"} in {canonical?.location?.state ?? "your jurisdiction"}. When nothing matches you'll see a coverage gap — not a guess.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="flex flex-col gap-2 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              setSubmitted(query.trim());
            }}
          >
            <label htmlFor="library-q" className="sr-only">
              Question
            </label>
            <Input id="library-q" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. Do I need GST registration?" maxLength={300} />
            <Button type="submit" disabled={query.trim().length < 2}>
              <Search /> Search
            </Button>
          </form>
          {search.isFetching ? <LoadingBlock rows={1} /> : search.error ? <ErrorState error={search.error} /> : search.data ? (
            search.data.coverage_gap ? (
              <div className="rounded-lg border border-[#f5d9b3] bg-[#fff8ee] p-3 text-sm text-[#7a4300]" role="status">
                <p className="font-semibold">Coverage gap</p>
                <p>{search.data.message}</p>
              </div>
            ) : (
              <ul className="space-y-3" aria-label="Library matches">
                {search.data.matches.map((m) => (
                  <li key={m.passage_id} className="rounded-lg border border-border p-3 text-sm">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-semibold text-navy">{m.entry_name}</p>
                      <Badge tone="outline">{m.heading}</Badge>
                      <Badge tone={m.is_stale ? "warning" : "success"}>Reviewed {date(m.reviewed_at)}</Badge>
                    </div>
                    <p className="mt-1">{m.text}</p>
                    <a href={m.source_url} target="_blank" rel="noopener noreferrer" className="mt-1 inline-block text-xs text-primary hover:underline">
                      {m.source_title}
                    </a>
                  </li>
                ))}
              </ul>
            )
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
