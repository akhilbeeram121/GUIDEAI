import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, MessageSquare, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { useAuth } from "@/hooks/useAuth";
import { useBusinessContext } from "./business/BusinessLayout";

interface MentorCommentRow {
  id: string;
  mentor_email: string;
  target_type: string;
  comment: string;
  status: "open" | "resolved";
  created_at: string;
}

interface MentorRecommendationRow {
  id: string;
  mentor_email: string;
  title: string;
  rationale: string;
  status: "proposed" | "accepted" | "rejected";
  created_at: string;
}

export default function MentorRecommendations() {
  const { business } = useBusinessContext();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isMentor = user?.roles?.includes("mentor");

  const [commentText, setCommentText] = useState("");
  const [recTitle, setRecTitle] = useState("");
  const [recRationale, setRecRationale] = useState("");

  const comments = useQuery({
    queryKey: ["business", business.id, "mentor-comments"],
    queryFn: () => api<MentorCommentRow[]>(`/businesses/${business.id}/mentor-comments/`),
  });

  const recs = useQuery({
    queryKey: ["business", business.id, "mentor-recommendations"],
    queryFn: () => api<MentorRecommendationRow[]>(`/businesses/${business.id}/mentor-recommendations/`),
  });

  const addComment = useMutation({
    mutationFn: () =>
      api(`/businesses/${business.id}/mentor-comments/`, {
        method: "POST",
        body: { target_type: "roadmap", comment: commentText },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", business.id, "mentor-comments"] });
      setCommentText("");
      toast.success("Comment posted");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const addRec = useMutation({
    mutationFn: () =>
      api(`/businesses/${business.id}/mentor-recommendations/`, {
        method: "POST",
        body: { title: recTitle, rationale: recRationale },
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", business.id, "mentor-recommendations"] });
      setRecTitle("");
      setRecRationale("");
      toast.success("Recommendation submitted");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  const reviewRec = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "accept" | "reject" }) =>
      api(`/mentor-recommendations/${id}/review/`, { method: "POST", body: { decision } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["business", business.id, "mentor-recommendations"] });
      toast.success("Recommendation reviewed");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Collaboration"
        title="Mentor Feedback & Recommendations"
        description="Mentors can leave comments and propose roadmap recommendations. Only the business owner can accept or reject proposals."
      />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MessageSquare className="size-5" aria-hidden="true" /> Mentor Comments
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              addComment.mutate();
            }}
          >
            <Input
              aria-label="Add mentor comment"
              placeholder="Write a comment or review note..."
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              required
            />
            <Button type="submit" disabled={addComment.isPending}>Post</Button>
          </form>

          {comments.isLoading ? (
            <LoadingBlock rows={2} />
          ) : comments.error ? (
            <ErrorState error={comments.error} onRetry={() => comments.refetch()} />
          ) : !comments.data?.length ? (
            <EmptyState title="No comments yet" description="Mentor comments on this workspace will appear here." />
          ) : (
            <ul className="space-y-2">
              {comments.data.map((c) => (
                <li key={c.id} className="rounded-lg border border-border p-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-navy">{c.mentor_email}</span>
                    <Badge tone={c.status === "resolved" ? "success" : "info"}>{c.status}</Badge>
                  </div>
                  <p className="mt-1">{c.comment}</p>
                  <p className="mt-1 text-xs text-muted-foreground">{dateTime(c.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="size-5" aria-hidden="true" /> Roadmap Recommendations
          </CardTitle>
          <CardDescription>Recommendations never alter business data directly until approved by the owner.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {isMentor ? (
            <form
              className="space-y-2 rounded-lg border border-border p-3"
              onSubmit={(e) => {
                e.preventDefault();
                addRec.mutate();
              }}
            >
              <Input placeholder="Recommendation title" value={recTitle} onChange={(e) => setRecTitle(e.target.value)} required />
              <Input placeholder="Rationale and suggested next steps" value={recRationale} onChange={(e) => setRecRationale(e.target.value)} required />
              <Button type="submit" disabled={addRec.isPending}>Submit recommendation</Button>
            </form>
          ) : null}

          {recs.isLoading ? (
            <LoadingBlock rows={2} />
          ) : recs.error ? (
            <ErrorState error={recs.error} onRetry={() => recs.refetch()} />
          ) : !recs.data?.length ? (
            <EmptyState title="No recommendations yet" description="Mentor roadmap proposals will appear here for owner review." />
          ) : (
            <ul className="space-y-3">
              {recs.data.map((r) => (
                <li key={r.id} className="rounded-lg border border-border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold text-navy">{r.title}</p>
                      <p className="text-xs text-muted-foreground">Proposed by {r.mentor_email}</p>
                    </div>
                    <Badge tone={r.status === "accepted" ? "success" : r.status === "rejected" ? "danger" : "warning"}>
                      {r.status}
                    </Badge>
                  </div>
                  <p className="mt-2">{r.rationale}</p>
                  {r.status === "proposed" && !isMentor ? (
                    <div className="mt-3 flex gap-2">
                      <Button size="sm" onClick={() => reviewRec.mutate({ id: r.id, decision: "accept" })}>
                        <Check className="mr-1 size-3.5" aria-hidden="true" /> Accept
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => reviewRec.mutate({ id: r.id, decision: "reject" })}>
                        <X className="mr-1 size-3.5" aria-hidden="true" /> Reject
                      </Button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
