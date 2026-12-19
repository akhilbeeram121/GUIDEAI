import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";

import { Callout } from "@/components/common/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, errorMessage } from "@/lib/api";

export default function AcceptMentorInvitation() {
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [accepted, setAccepted] = useState(false);

  const accept = useMutation({
    mutationFn: () =>
      api("/mentor-invitations/accept/", {
        method: "POST",
        body: { token: token.trim(), password, password_confirmation: confirm },
      }),
    onSuccess: () => {
      setAccepted(true);
      toast.success("Mentor account activated");
    },
    onError: (e) => toast.error(errorMessage(e)),
  });

  return (
    <div className="mx-auto flex min-h-screen max-w-md items-center p-6">
      <Card className="w-full">
        <CardHeader>
          <CardTitle>Accept Mentor Invitation</CardTitle>
          <CardDescription>Set your password to activate your GuidAI mentor account.</CardDescription>
        </CardHeader>
        <CardContent>
          {accepted ? (
            <div className="space-y-4">
              <Callout tone="info" title="Account activated">
                Your mentor account is ready. You can now sign in.
              </Callout>
              <Button asChild className="w-full">
                <Link to="/login">Go to Sign in</Link>
              </Button>
            </div>
          ) : (
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                accept.mutate();
              }}
            >
              <div>
                <label htmlFor="inv-token" className="block text-xs font-medium text-navy">Invitation token</label>
                <Input id="inv-token" value={token} onChange={(e) => setToken(e.target.value)} required />
              </div>
              <div>
                <label htmlFor="inv-password" className="block text-xs font-medium text-navy">Password</label>
                <Input id="inv-password" type="password" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} required />
              </div>
              <div>
                <label htmlFor="inv-confirm" className="block text-xs font-medium text-navy">Confirm password</label>
                <Input id="inv-confirm" type="password" minLength={8} value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
              </div>
              <Button type="submit" className="w-full" disabled={accept.isPending}>
                {accept.isPending ? "Activating…" : "Activate mentor account"}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
