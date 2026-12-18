import { useQuery } from "@tanstack/react-query";
import { BookOpen, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { RequirementsSection } from "@/components/sections/RequirementsSection";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { keys } from "@/hooks/queries";
import { api } from "@/lib/api";
import { date } from "@/lib/format";
import { useBusinessContext } from "./BusinessLayout";

interface SearchResult {
  matches: { passage_id: string; score: number; heading: string; text: string; entry_name: string; jurisdiction: string; source_title: string; source_url: string; official_url: string; reviewed_at: string; is_stale: boolean }[];
  coverage_gap: boolean;
  message: string;
  searched_passages: number;
}

export default function Requirements() {
  const { business } = useBusinessContext();
  const data = useQuery({ queryKey: keys.requirements(business.id), queryFn: () => api<any>(`/businesses/${business.id}/requirements/`) });
  const canonical = business.profile.canonical;
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const params = new URLSearchParams({ q: submitted, activity: canonical?.classification?.activity?.primary ?? "", state: canonical?.location?.state ?? "", country: canonical?.location?.country ?? "India" });
  const search = useQuery({
    queryKey: ["library-search", business.id, submitted],
    queryFn: () => api<SearchResult>(`/requirements-library/search/?${params.toString()}`),
    enabled: submitted.length >= 2,
  });
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Business Requirements Agent"
        title="Licences & requirements"
        description="Labels follow the facts in your profile and reviewed official sources. Uncertain items are marked “Needs confirmation”."
        actions={
          <Button asChild variant="outline">
            <Link to={`/app/b/${business.id}/analysis`}>Re-check requirements</Link>
          </Button>
        }
      />
      {data.isLoading ? <LoadingBlock /> : data.error ? <ErrorState error={data.error} onRetry={() => data.refetch()} /> : data.data?.available ? <RequirementsSection data={data.data} module={{ status: data.data.status }} /> : <RequirementsSection data={null} />}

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
            className="flex gap-2"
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
