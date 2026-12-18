import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, LoaderCircle } from "lucide-react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { z } from "zod";

import { PageHeader } from "@/components/common/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { keys } from "@/hooks/queries";
import { api, ApiError } from "@/lib/api";
import type { WorkspaceDetail } from "@/lib/types";

export const CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "AUD", "CAD", "JPY"];
export const TIMEZONES = ["Asia/Kolkata", "Asia/Dubai", "Asia/Singapore", "Europe/London", "Europe/Berlin", "America/New_York", "America/Los_Angeles", "Australia/Sydney", "UTC"];

export const businessSchema = z.object({
  name: z.string().trim().min(2, "Enter a business name of at least 2 characters.").max(120, "Keep the name under 120 characters."),
  currency: z.string().length(3),
  timezone: z.string().min(1),
});

export default function NewBusiness() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const form = useForm<z.infer<typeof businessSchema>>({ resolver: zodResolver(businessSchema), defaultValues: { name: "", currency: "INR", timezone: "Asia/Kolkata" } });
  const create = useMutation({
    mutationFn: (values: z.infer<typeof businessSchema>) => api<WorkspaceDetail>("/businesses/", { method: "POST", body: values }),
    onSuccess: (business) => {
      queryClient.invalidateQueries({ queryKey: keys.businesses });
      toast.success("Workspace created. Let's start your briefing.");
      navigate(`/app/b/${business.id}/onboarding`);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.fieldErrors().name) form.setError("name", { message: error.fieldErrors().name });
      else toast.error(error instanceof Error ? error.message : "Could not create the workspace.");
    },
  });
  const { errors } = form.formState;
  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader eyebrow="New workspace" title="Create a business workspace" description="Currency and time zone are stored per business — GuidAI never assumes them. You can change them later." />
      <Card>
        <CardContent className="pt-5">
          <form className="grid gap-4" noValidate onSubmit={form.handleSubmit((values) => create.mutate(values))}>
            <Field label="Business or idea name" htmlFor="name" error={errors.name?.message} hint="A working name is fine, for example “Sweet Crust Bakery”.">
              <Input id="name" autoFocus aria-invalid={!!errors.name} aria-describedby="name-error" {...form.register("name")} />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Currency" htmlFor="currency">
                <NativeSelect id="currency" {...form.register("currency")}>
                  {CURRENCIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label="Time zone" htmlFor="timezone">
                <NativeSelect id="timezone" {...form.register("timezone")}>
                  {TIMEZONES.map((tz) => (
                    <option key={tz}>{tz}</option>
                  ))}
                </NativeSelect>
              </Field>
            </div>
            <div className="flex justify-end">
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? <LoaderCircle className="animate-spin" /> : null} Create and start briefing <ArrowRight />
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
