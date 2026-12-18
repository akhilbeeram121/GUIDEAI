import { useMutation } from "@tanstack/react-query";
import { Bot, Download, LoaderCircle, Search, ShieldCheck, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";

import { ErrorState, LoadingBlock, PageHeader } from "@/components/common/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { useSystemStatus } from "@/hooks/queries";
import { useAuth } from "@/hooks/useAuth";
import { api, ApiError, downloadFile, errorMessage } from "@/lib/api";

function ProviderRow({ icon: Icon, name, status }: { icon: typeof Bot; name: string; status: { available: boolean; provider: string; reason?: string; message?: string; model?: string; demo?: boolean } }) {
  return (
    <div className="flex items-start justify-between gap-3 rounded-lg border border-border p-3">
      <div className="flex gap-3">
        <Icon className="mt-0.5 size-5 text-navy" aria-hidden="true" />
        <div>
          <p className="font-medium">{name}</p>
          <p className="text-xs text-muted-foreground">
            {status.available ? `Provider: ${status.provider}${status.model ? ` · model ${status.model}` : ""}` : status.message ?? "Not configured"}
          </p>
        </div>
      </div>
      <Badge tone={status.available ? (status.demo ? "accent" : "success") : "warning"}>{status.available ? (status.demo ? "Demo fixtures" : "Configured") : "Configuration required"}</Badge>
    </div>
  );
}

export default function AccountPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const status = useSystemStatus();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const exportData = useMutation({ mutationFn: () => downloadFile("/account/export/", "guidai-account-export.json"), onError: (e) => toast.error(errorMessage(e)) });
  const changePassword = useMutation({
    mutationFn: () => api("/auth/password/", { method: "POST", body: { current_password: current, new_password: next } }),
    onSuccess: () => {
      toast.success("Password changed.");
      setCurrent("");
      setNext("");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: () => api("/account/delete/", { method: "POST", body: { password, confirm } }),
    onSuccess: async () => {
      // Leave the protected page first so the sign-in redirect does not fire for a deleted account.
      navigate("/", { replace: true });
      await logout().catch(() => undefined);
      toast.success("Your account and all business data were deleted.");
    },
    onError: (e) => setDeleteError(e instanceof ApiError ? Object.values(e.fieldErrors())[0] ?? e.message : errorMessage(e)),
  });

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Account & privacy" description={`Signed in as ${user?.email}. Manage your data and see how AI and research providers are configured.`} />

      <Card>
        <CardHeader>
          <CardTitle>AI and research providers</CardTitle>
          <CardDescription>GuidAI never substitutes simulated results for missing providers in live mode. Keys are configured on the server, never in the browser.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {status.isLoading ? <LoadingBlock rows={1} /> : status.error ? <ErrorState error={status.error} /> : status.data ? (
            <>
              <ProviderRow icon={Bot} name="Language model (extraction, synthesis, planning)" status={status.data.llm} />
              <ProviderRow icon={Search} name="Web search (market and competitor evidence)" status={status.data.search} />
              <p className="text-xs text-muted-foreground">
                Paid calls {status.data.paid_calls_enabled ? "enabled" : "disabled"} · up to {status.data.limits.external_calls_per_run} external calls per analysis, {status.data.limits.timeout_seconds}s timeout, {status.data.limits.transient_retries} retry ·
                today: {status.data.usage_today.llm_calls} LLM / {status.data.usage_today.search_calls} search calls.
              </p>
              {status.data.dev_tools ? <DevTools enabled={status.data.search_failure_simulated} onChanged={() => status.refetch()} /> : null}
            </>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Change password</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
            onSubmit={(e) => {
              e.preventDefault();
              changePassword.mutate();
            }}
          >
            <Field label="Current password" htmlFor="current-password">
              <Input id="current-password" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
            </Field>
            <Field label="New password" htmlFor="new-password">
              <Input id="new-password" type="password" autoComplete="new-password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} required />
            </Field>
            <Button type="submit" disabled={changePassword.isPending || !current || next.length < 8}>
              Update
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="size-5" aria-hidden="true" /> Your data
          </CardTitle>
          <CardDescription>Download everything GuidAI stores about you and your businesses, or delete your account permanently.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Button variant="outline" onClick={() => exportData.mutate()} disabled={exportData.isPending}>
            {exportData.isPending ? <LoaderCircle className="animate-spin" /> : <Download />} Export my data (JSON)
          </Button>
          <Dialog>
            <DialogTrigger asChild>
              <Button variant="destructive">
                <Trash2 /> Delete account
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Delete your account?</DialogTitle>
                <DialogDescription>This permanently deletes your account, every business workspace, conversations, reports, tasks and records, and signs out all sessions. This cannot be undone.</DialogDescription>
              </DialogHeader>
              <form
                className="grid gap-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  setDeleteError(null);
                  remove.mutate();
                }}
              >
                <Field label="Password" htmlFor="delete-password">
                  <Input id="delete-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
                </Field>
                <Field label='Type "DELETE" to confirm' htmlFor="delete-confirm">
                  <Input id="delete-confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
                </Field>
                {deleteError ? (
                  <p role="alert" className="text-sm text-destructive">
                    {deleteError}
                  </p>
                ) : null}
                <DialogFooter>
                  <Button type="submit" variant="destructive" disabled={remove.isPending || confirm !== "DELETE" || !password}>
                    {remove.isPending ? <LoaderCircle className="animate-spin" /> : null} Permanently delete
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </CardContent>
      </Card>
    </div>
  );
}

function DevTools({ enabled, onChanged }: { enabled: boolean; onChanged: () => void }) {
  const toggle = useMutation({
    mutationFn: (value: boolean) => api("/dev/search-failure/", { method: "POST", body: { enabled: value } }),
    onSuccess: (_, value) => {
      toast.success(value ? "Search outage simulated (demo mode)." : "Search restored.");
      onChanged();
    },
  });
  return (
    <div className="rounded-lg border border-dashed border-[#ffd29e] bg-[#fff8ee] p-3 text-sm">
      <p className="font-medium text-[#6b3500]">Developer tools (demo mode only)</p>
      <p className="text-xs text-muted-foreground">Simulate a search provider outage to verify partial results and retries.</p>
      <Button size="sm" variant="outline" className="mt-2" onClick={() => toggle.mutate(!enabled)} disabled={toggle.isPending}>
        {enabled ? "Restore search" : "Simulate search outage"}
      </Button>
    </div>
  );
}
