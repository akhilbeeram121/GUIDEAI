import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { Logo } from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { useAuth } from "@/hooks/useAuth";
import { ApiError } from "@/lib/api";

export const loginSchema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});

export const registerSchema = z
  .object({
    full_name: z.string().trim().max(150, "Keep your name under 150 characters.").optional(),
    email: z.email("Enter a valid email address."),
    password: z.string().min(8, "Use at least 8 characters.").max(128, "Use at most 128 characters.").refine((v) => !/^\d+$/.test(v), "The password cannot be only numbers."),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { message: "Passwords do not match.", path: ["confirm"] });

function safeNext(next: string | null, roles?: string[]): string {
  const isAdmin = Boolean(roles?.includes("admin"));
  if (next && (next.startsWith("/app") || (isAdmin && next.startsWith("/admin")))) {
    return next;
  }
  return isAdmin ? "/admin" : "/app";
}

function AuthLayout({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <div className="flex flex-col justify-center px-5 py-10 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <Link to="/" aria-label="GuidAI home">
            <Logo />
          </Link>
          <h1 className="mt-8 text-2xl font-semibold">{title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </div>
      <div className="relative hidden overflow-hidden bg-navy lg:block" aria-hidden="true">
        <div className="bg-grid absolute inset-0 opacity-30" />
        <div className="relative flex h-full flex-col justify-end p-12 text-white">
          <p className="text-3xl font-semibold leading-snug text-white">“Evidence over confidence. Action over information.”</p>
          <p className="mt-3 max-w-md text-white/75">GuidAI keeps your profile, research, numbers, requirements and plan in one place — and tells you honestly when something is unknown.</p>
        </div>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { user, login } = useAuth();
  const [params] = useSearchParams();
  const location = useLocation();
  // Right after an explicit sign-out the cached user may still be present for a moment; show the form.
  const signedOut = (location.state as { signedOut?: boolean } | null)?.signedOut === true;
  const navigate = useNavigate();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });
  if (user && !signedOut) return <Navigate to={safeNext(params.get("next"), user.roles)} replace />;

  const onSubmit = form.handleSubmit(async (values) => {
    setFormError(null);
    try {
      const loggedIn = await login(values.email, values.password);
      navigate(safeNext(params.get("next"), loggedIn.roles), { replace: true });
    } catch (error) {
      setFormError(error instanceof ApiError ? error.message : "Could not sign in. Please try again.");
    }
  });
  const { errors, isSubmitting } = form.formState;
  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to your GuidAI workspace.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Field label="Email" htmlFor="email" error={errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" aria-invalid={!!errors.email} aria-describedby="email-error" {...form.register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}>
          <Input id="password" type="password" autoComplete="current-password" aria-invalid={!!errors.password} aria-describedby="password-error" {...form.register("password")} />
        </Field>
        {formError ? (
          <p role="alert" className="rounded-lg border border-[#f4c7c7] bg-[#fdf6f6] px-3 py-2 text-sm text-[#9b1c1c]">
            {formError}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? <LoaderCircle className="animate-spin" /> : null} Sign in
        </Button>
      </form>
      <p className="mt-6 text-sm text-muted-foreground">
        New to GuidAI?{" "}
        <Link to="/register" className="font-semibold text-primary hover:underline">
          Create an account
        </Link>
      </p>
    </AuthLayout>
  );
}

export function RegisterPage() {
  const { user, register: registerUser } = useAuth();
  const [formError, setFormError] = useState<string | null>(null);
  const form = useForm<z.infer<typeof registerSchema>>({ resolver: zodResolver(registerSchema), defaultValues: { full_name: "", email: "", password: "", confirm: "" } });
  // Set before the request so the render that first sees the new user sends them to workspace creation.
  const [registering, setRegistering] = useState(false);
  if (user) return <Navigate to={registering ? "/app/new" : "/app"} replace />;

  const onSubmit = form.handleSubmit(async (values) => {
    setFormError(null);
    setRegistering(true);
    try {
      await registerUser(values.email, values.password, values.full_name ?? "");
    } catch (error) {
      setRegistering(false);
      if (error instanceof ApiError) {
        const fields = error.fieldErrors();
        let mapped = false;
        for (const key of ["email", "password", "full_name"] as const) {
          if (fields[key]) {
            form.setError(key, { message: fields[key] });
            mapped = true;
          }
        }
        if (!mapped) setFormError(error.message);
      } else {
        setFormError("Could not create the account. Please try again.");
      }
    }
  });
  const { errors, isSubmitting } = form.formState;
  return (
    <AuthLayout title="Create your account" subtitle="Your workspace is private to you.">
      <form onSubmit={onSubmit} noValidate className="space-y-4">
        <Field label="Your name (optional)" htmlFor="full_name" error={errors.full_name?.message}>
          <Input id="full_name" autoComplete="name" {...form.register("full_name")} />
        </Field>
        <Field label="Email" htmlFor="email" error={errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" aria-invalid={!!errors.email} aria-describedby="email-error" {...form.register("email")} />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message} hint="At least 8 characters; avoid common passwords.">
          <Input id="password" type="password" autoComplete="new-password" aria-invalid={!!errors.password} aria-describedby="password-error" {...form.register("password")} />
        </Field>
        <Field label="Confirm password" htmlFor="confirm" error={errors.confirm?.message}>
          <Input id="confirm" type="password" autoComplete="new-password" aria-invalid={!!errors.confirm} aria-describedby="confirm-error" {...form.register("confirm")} />
        </Field>
        {formError ? (
          <p role="alert" className="rounded-lg border border-[#f4c7c7] bg-[#fdf6f6] px-3 py-2 text-sm text-[#9b1c1c]">
            {formError}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? <LoaderCircle className="animate-spin" /> : null} Create account
        </Button>
      </form>
      <p className="mt-6 text-sm text-muted-foreground">
        Already have an account?{" "}
        <Link to="/login" className="font-semibold text-primary hover:underline">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  );
}
