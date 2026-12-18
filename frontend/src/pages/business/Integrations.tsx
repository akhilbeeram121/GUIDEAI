import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, LoaderCircle, Plug, RefreshCw, Unplug, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TD, TH, THead, TR } from "@/components/ui/misc";
import { keys } from "@/hooks/queries";
import { api, errorMessage } from "@/lib/api";
import { dateTime, money } from "@/lib/format";
import type { Connection, ImportBatch } from "@/lib/types";
import { useBusinessContext } from "./BusinessLayout";

const ROW_TONE: Record<string, "success" | "neutral" | "warning" | "danger"> = { new: "success", duplicate: "neutral", changed: "warning", invalid: "danger", valid: "success" };
const ROW_LABEL: Record<string, string> = { new: "New", duplicate: "Already imported", changed: "Changed — review", invalid: "Error", valid: "Valid" };

function Preview({ batch, onDone }: { batch: ImportBatch; onDone: () => void }) {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const commit = useMutation({
    mutationFn: () => api<ImportBatch>(`/import-batches/${batch.id}/commit/`, { method: "POST" }),
    onSuccess: (result) => {
      toast.success(`Imported ${result.summary.written} new record(s). ${result.summary.skipped_duplicates} duplicate(s) skipped, ${result.summary.flagged_for_review} flagged for review.`);
      queryClient.invalidateQueries({ queryKey: keys.records(business.id) });
      queryClient.invalidateQueries({ queryKey: ["business", business.id] });
      onDone();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const discard = useMutation({ mutationFn: () => api(`/import-batches/${batch.id}/discard/`, { method: "POST" }), onSuccess: onDone });
  const s = batch.summary;
  return (
    <Card className="border-primary/40">
      <CardHeader>
        <CardTitle>Preview — {batch.filename}</CardTitle>
        <CardDescription>Nothing is written until you confirm. Only new valid rows are imported; rows with errors are skipped.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-2 text-sm" aria-live="polite">
          <Badge tone="success">{s.new} new</Badge>
          <Badge tone="neutral">{s.duplicate} already imported</Badge>
          <Badge tone="warning">{s.changed} changed</Badge>
          <Badge tone="danger">{s.invalid} with errors</Badge>
        </div>
        <Table>
          <caption className="sr-only">Import preview rows</caption>
          <THead>
            <tr>
              <TH>Line</TH>
              <TH>Source ID</TH>
              <TH>Date</TH>
              <TH>Type</TH>
              <TH className="text-right">Amount</TH>
              <TH>Result</TH>
            </tr>
          </THead>
          <tbody>
            {batch.rows.map((row) => (
              <TR key={row.line}>
                <TD>{row.line}</TD>
                <TD>{row.data.source_id || "—"}</TD>
                <TD>{row.data.date ?? "—"}</TD>
                <TD>{row.data.kind ?? "—"}</TD>
                <TD className="text-right">{row.data.amount ? money(row.data.amount, row.data.currency || business.currency, { decimals: 2 }) : "—"}</TD>
                <TD>
                  <Badge tone={ROW_TONE[row.status]}>{ROW_LABEL[row.status]}</Badge>
                  {row.errors.length ? <p className="mt-1 text-xs text-destructive">{row.errors.join(" ")}</p> : null}
                </TD>
              </TR>
            ))}
          </tbody>
        </Table>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => commit.mutate()} disabled={commit.isPending || !(s.new || s.changed)}>
            {commit.isPending ? <LoaderCircle className="animate-spin" /> : null} Import {s.new} new row(s)
          </Button>
          <Button variant="ghost" onClick={() => discard.mutate()}>
            Discard
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

export default function Integrations() {
  const { business } = useBusinessContext();
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [token, setToken] = useState("");
  const data = useQuery({
    queryKey: ["business", business.id, "integrations"],
    queryFn: () => api<{ connections: Connection[]; available_providers: any[] }>(`/businesses/${business.id}/integrations/`),
  });
  const changes = useQuery({ queryKey: ["business", business.id, "import-changes"], queryFn: () => api<any[]>(`/businesses/${business.id}/import-changes/`) });
  const history = useQuery({ queryKey: ["business", business.id, "import-batches"], queryFn: () => api<any[]>(`/businesses/${business.id}/import-batches/`) });
  const refresh = () => {
    data.refetch();
    changes.refetch();
    history.refetch();
  };
  const connect = useMutation({
    mutationFn: (body: object) => api<Connection>(`/businesses/${business.id}/integrations/`, { method: "POST", body }),
    onSuccess: () => {
      toast.success("Connected (read-only).");
      setToken("");
      refresh();
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const upload = useMutation({
    mutationFn: async ({ connection, file }: { connection: Connection; file: File }) => {
      const form = new FormData();
      form.append("file", file);
      return api<ImportBatch>(`/integrations/${connection.id}/csv-preview/`, { method: "POST", form });
    },
    onSuccess: (b) => setBatch(b),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const sync = useMutation({ mutationFn: (id: string) => api<ImportBatch>(`/integrations/${id}/sync/`, { method: "POST" }), onSuccess: (b) => setBatch(b), onError: (e) => toast.error(errorMessage(e)) });
  const disconnect = useMutation({
    mutationFn: (id: string) => api(`/integrations/${id}/`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Disconnected. Stored credentials were cleared; imported records are kept.");
      refresh();
    },
  });
  const resolve = useMutation({ mutationFn: ({ id, accept }: { id: string; accept: boolean }) => api(`/import-changes/${id}/resolve/`, { method: "POST", body: { accept } }), onSuccess: () => (changes.refetch(), queryClient.invalidateQueries({ queryKey: keys.records(business.id) })) });

  if (data.isLoading) return <LoadingBlock label="Loading integrations" />;
  if (data.error || !data.data) return <ErrorState error={data.error} onRetry={() => data.refetch()} />;
  const csvSource = data.data.connections.find((c) => c.provider === "csv_upload" && c.status === "connected");
  const sandbox = data.data.available_providers.find((p) => p.provider === "sandbox_accounting");

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Read-only data" title="Integrations" description="Import sales and expenses from CSV files or a read-only accounting connector. GuidAI never writes back to your sources." />
      {batch ? <Preview batch={batch} onDone={() => (setBatch(null), refresh())} /> : null}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileSpreadsheet className="size-5" aria-hidden="true" /> CSV import
            </CardTitle>
            <CardDescription>Required columns: source_id, date, type (sale/expense), amount, currency. Optional: description, category, status (paid/received/pending).</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {csvSource ? (
              <>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".csv,text/csv"
                  className="sr-only"
                  id="csv-file"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) upload.mutate({ connection: csvSource, file });
                    e.target.value = "";
                  }}
                />
                <Button onClick={() => fileRef.current?.click()} disabled={upload.isPending}>
                  {upload.isPending ? <LoaderCircle className="animate-spin" /> : <Upload />} Upload CSV for preview
                </Button>
                <p className="text-xs text-muted-foreground">Source: {csvSource.display_name}. Each source ID is imported once; re-uploading skips duplicates and flags changed values.</p>
              </>
            ) : (
              <Button onClick={() => connect.mutate({ provider: "csv_upload", display_name: "CSV import" })} disabled={connect.isPending}>
                <Plug /> Set up CSV import
              </Button>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Plug className="size-5" aria-hidden="true" /> Accounting connector
            </CardTitle>
            <CardDescription>{sandbox?.note}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {sandbox?.enabled ? (
              <form
                className="grid gap-2 sm:grid-cols-[1fr_auto] sm:items-end"
                onSubmit={(e) => {
                  e.preventDefault();
                  connect.mutate({ provider: "sandbox_accounting", token });
                }}
              >
                <Field label="Sandbox token" htmlFor="sandbox-token" hint="Test tokens start with “sandbox-”. Stored encrypted; cleared on disconnect.">
                  <Input id="sandbox-token" type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} />
                </Field>
                <Button type="submit" disabled={!token || connect.isPending}>
                  Connect (read-only)
                </Button>
              </form>
            ) : (
              <Callout tone="info">The sandbox connector is disabled in this environment. A live provider needs owner selection and credentials.</Callout>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Connected sources</CardTitle>
        </CardHeader>
        <CardContent>
          {!data.data.connections.length ? (
            <EmptyState title="No sources yet" description="Set up CSV import or connect the sandbox connector." className="py-6" />
          ) : (
            <ul className="divide-y divide-border">
              {data.data.connections.map((c) => (
                <li key={c.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between" data-connection={c.provider}>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-medium">{c.display_name}</p>
                      <Badge tone={c.status === "connected" ? "success" : c.status === "error" ? "danger" : "neutral"}>{c.status}</Badge>
                      {c.is_test_adapter ? <Badge tone="accent">Test adapter</Badge> : null}
                      {c.scopes.map((s) => (
                        <Badge key={s} tone="outline">
                          {s}
                        </Badge>
                      ))}
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {c.account_label ? `${c.account_label} · ` : ""}connected {dateTime(c.connected_at, business.timezone)}
                      {c.last_synced_at ? ` · last sync ${dateTime(c.last_synced_at, business.timezone)}` : ""} · credentials {c.has_credentials ? "stored (encrypted)" : "none"}
                    </p>
                  </div>
                  {c.status !== "disconnected" ? (
                    <div className="flex gap-2">
                      {c.provider !== "csv_upload" ? (
                        <Button size="sm" variant="outline" onClick={() => sync.mutate(c.id)} disabled={sync.isPending}>
                          {sync.isPending ? <LoaderCircle className="animate-spin" /> : <RefreshCw />} Sync to preview
                        </Button>
                      ) : null}
                      <ConfirmDialog
                        title={`Disconnect ${c.display_name}?`}
                        description="Stored credentials are deleted and syncing stops. Records already imported stay in GuidAI."
                        confirmLabel="Disconnect"
                        destructive
                        onConfirm={() => disconnect.mutateAsync(c.id)}
                        trigger={
                          <Button size="sm" variant="ghost">
                            <Unplug /> Disconnect
                          </Button>
                        }
                      />
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {changes.data?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Changed in source — review</CardTitle>
            <CardDescription>These transactions were imported before and now have different values in the source. Nothing was overwritten.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2 text-sm">
              {changes.data.map((item) => (
                <li key={item.id} className="flex flex-col gap-2 rounded-lg border border-border p-3 sm:flex-row sm:items-center sm:justify-between">
                  <span>
                    <span className="font-medium">{item.source_id}</span>: {money(item.last_values.amount, item.last_values.currency)} → {money(item.pending_change.values.amount, item.pending_change.values.currency)}
                  </span>
                  <span className="flex gap-2">
                    <Button size="sm" onClick={() => resolve.mutate({ id: item.id, accept: true })}>
                      Apply change
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => resolve.mutate({ id: item.id, accept: false })}>
                      Keep current
                    </Button>
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {history.data?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Import history</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {history.data.map((b) => (
                <li key={b.id} className="flex flex-wrap items-center gap-2">
                  <Badge tone={b.status === "committed" ? "success" : "neutral"}>{b.status}</Badge>
                  <span>{b.filename}</span>
                  <span className="text-xs text-muted-foreground">
                    {dateTime(b.created_at, business.timezone)} · {b.summary.written ?? 0} written · {b.summary.invalid ?? 0} errors
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
