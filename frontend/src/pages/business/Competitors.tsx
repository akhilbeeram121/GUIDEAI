import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle, Plus, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { CompetitorSection } from "@/components/sections/CompetitorSection";
import { evidenceIndex, useLatestReport } from "@/components/sections/useReport";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Switch } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import type { Competitor } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

export const competitorSchema = z.object({
  name: z.string().trim().min(2, "Enter the competitor's name."),
  location: z.string().max(200).optional(),
  website: z.union([z.literal(""), z.url("Enter a full URL starting with https://")]).optional(),
  products: z.string().max(500).optional(),
});

export default function Competitors() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const report = useLatestReport(business.id);
  const [showRemoved, setShowRemoved] = useState(false);
  const list = useQuery({
    queryKey: [...keys.competitors(business.id), showRemoved],
    queryFn: () => api<Competitor[]>(`/businesses/${business.id}/competitors/${showRemoved ? "?include_removed=true" : ""}`),
  });
  const form = useForm<z.infer<typeof competitorSchema>>({ resolver: zodResolver(competitorSchema), defaultValues: { name: "", location: "", website: "", products: "" } });
  const refresh = () => queryClient.invalidateQueries({ queryKey: keys.competitors(business.id) });
  const add = useMutation({
    mutationFn: (values: z.infer<typeof competitorSchema>) =>
      api(`/businesses/${business.id}/competitors/`, {
        method: "POST",
        body: { ...values, products: (values.products ?? "").split(",").map((p) => p.trim()).filter(Boolean) },
      }),
    onSuccess: () => {
      toast.success("Competitor added. It will be included in the next competitor analysis.");
      form.reset();
      refresh();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({ mutationFn: (id: string) => api(`/competitors/${id}/`, { method: "DELETE" }), onSuccess: () => (toast.success("Removed from your list. Old reports keep their snapshot."), refresh()) });
  const restore = useMutation({ mutationFn: (id: string) => api(`/competitors/${id}/`, { method: "PATCH", body: { restore: true } }), onSuccess: () => refresh() });
  const { errors } = form.formState;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Competitor Intelligence Agent"
        title="Competitors"
        description="Only details a source states are shown; everything else stays “Unknown”. Add competitors you know — they are labelled as yours."
        actions={
          <Button asChild variant="outline">
            <Link to={`/app/b/${business.id}/analysis`}>Re-run comparison</Link>
          </Button>
        }
      />
      {report.isLoading ? <LoadingBlock rows={2} /> : report.error ? <ErrorState error={report.error} /> : <CompetitorSection data={report.data?.sections?.competitors} evidence={evidenceIndex(report.data)} module={report.data?.sections?.modules?.competitor_intelligence} />}

      <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Your managed list</CardTitle>
              <CardDescription>Discovered and user-added competitors saved for this business.</CardDescription>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <Switch checked={showRemoved} onCheckedChange={setShowRemoved} aria-label="Show removed competitors" /> Show removed
            </label>
          </CardHeader>
          <CardContent>
            {list.isLoading ? (
              <LoadingBlock rows={2} />
            ) : list.error ? (
              <ErrorState error={list.error} onRetry={() => list.refetch()} />
            ) : !list.data?.length ? (
              <p className="text-sm text-muted-foreground">No competitors saved yet.</p>
            ) : (
              <ul className="divide-y divide-border">
                {list.data.map((c) => (
                  <li key={c.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between" data-competitor={c.name}>
                    <div className="min-w-0">
                      <p className="font-medium">{c.name}</p>
                      <p className="text-xs text-muted-foreground">
                        {c.location || "Location unknown"} · unknown: {c.unknown_fields.join(", ") || "none"}
                      </p>
                      <div className="mt-1 flex gap-1">
                        <Badge tone={c.origin === "user_added" ? "outline" : "info"}>{c.origin === "user_added" ? "Added by you" : "From sources"}</Badge>
                        {!c.is_active ? <Badge tone="neutral">Removed</Badge> : null}
                        {c.is_demo ? <Badge tone="accent">Demo data</Badge> : null}
                      </div>
                    </div>
                    {c.is_active ? (
                      <ConfirmDialog
                        title={`Remove ${c.name}?`}
                        description="It will no longer be used in new analyses. Saved reports keep their original snapshot."
                        confirmLabel="Remove"
                        destructive
                        onConfirm={() => remove.mutateAsync(c.id)}
                        trigger={
                          <Button size="sm" variant="ghost" aria-label={`Remove ${c.name}`}>
                            <Trash2 /> Remove
                          </Button>
                        }
                      />
                    ) : (
                      <Button size="sm" variant="ghost" onClick={() => restore.mutate(c.id)}>
                        <Undo2 /> Restore
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Add a competitor you know</CardTitle>
          </CardHeader>
          <CardContent>
            <form className="grid gap-3" noValidate onSubmit={form.handleSubmit((values) => add.mutate(values))}>
              <Field label="Name" htmlFor="c-name" error={errors.name?.message}>
                <Input id="c-name" aria-invalid={!!errors.name} aria-describedby="c-name-error" {...form.register("name")} />
              </Field>
              <Field label="Location (optional)" htmlFor="c-location">
                <Input id="c-location" {...form.register("location")} />
              </Field>
              <Field label="Website (optional)" htmlFor="c-website" error={errors.website?.message}>
                <Input id="c-website" type="url" placeholder="https://" aria-invalid={!!errors.website} aria-describedby="c-website-error" {...form.register("website")} />
              </Field>
              <Field label="Products (optional, comma separated)" htmlFor="c-products">
                <Input id="c-products" {...form.register("products")} />
              </Field>
              <Button type="submit" disabled={add.isPending}>
                {add.isPending ? <LoaderCircle className="animate-spin" /> : <Plus />} Add competitor
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
