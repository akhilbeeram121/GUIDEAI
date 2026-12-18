import { ArrowRight, Calculator, CircleCheck, Compass, Landmark, ListChecks, MessageSquare, ShieldCheck, Sparkles } from "lucide-react";
import { Link } from "react-router";

import { Logo } from "@/components/common/Logo";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/useAuth";

const LOOP = ["Understand", "Research", "Evaluate", "Decide", "Execute", "Measure", "Improve"];

const FEATURES = [
  { icon: MessageSquare, title: "A briefing, not a form", body: "Describe your business in your own words. GuidAI asks one useful question at a time, skips what it already knows and keeps unknowns unknown." },
  { icon: Compass, title: "Research with sources", body: "Market and competitor findings carry their source, access date and confidence — or an honest note when no evidence was found." },
  { icon: Calculator, title: "Transparent numbers", body: "Contribution, margins, break-even and scenarios come from tested calculations. Every formula and input is visible and editable." },
  { icon: Landmark, title: "Requirements, carefully labelled", body: "Licences and registrations are labelled mandatory, conditional or needs confirmation, with official links and verification dates." },
  { icon: ListChecks, title: "A plan you can run", body: "A 30/60/90-day roadmap where every task traces back to a finding, requirement, calculation or goal — then track progress." },
  { icon: ShieldCheck, title: "Your workspace, private", body: "Each business is an isolated workspace. Export or delete your data at any time." },
];

export function Landing() {
  const { user } = useAuth();
  const start = user ? "/app" : "/register";
  return (
    <div className="min-h-dvh bg-background">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Logo />
        <nav className="flex items-center gap-2" aria-label="Primary">
          {user ? (
            <Button asChild variant="navy">
              <Link to="/app">Open workspace</Link>
            </Button>
          ) : (
            <>
              <Button asChild variant="ghost">
                <Link to="/login">Sign in</Link>
              </Button>
              <Button asChild>
                <Link to="/register">Get started</Link>
              </Button>
            </>
          )}
        </nav>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div className="bg-grid absolute inset-0 [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_70%)]" aria-hidden="true" />
          <div className="relative mx-auto grid max-w-6xl gap-12 px-5 pb-16 pt-10 lg:grid-cols-[1.1fr_0.9fr] lg:pt-16">
            <div>
              <p className="inline-flex items-center gap-2 rounded-full border border-[#ffd29e] bg-[#fff3e2] px-3 py-1 text-xs font-semibold text-[#7a3d00]">
                <Sparkles className="size-3.5" aria-hidden="true" /> Business intelligence & execution for entrepreneurs
              </p>
              <h1 className="mt-5 text-4xl font-bold leading-[1.08] text-navy sm:text-5xl lg:text-[3.4rem]">
                Your AI partner for <span className="text-primary">business growth</span>.
              </h1>
              <p className="mt-5 max-w-xl text-lg text-muted-foreground">
                GuidAI turns your business idea into evidence-informed decisions and a plan you can execute — research with sources, calculations you can check,
                requirements with official links, and progress you can measure.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Button asChild size="lg" variant="accent">
                  <Link to={start}>
                    Start your business briefing <ArrowRight />
                  </Link>
                </Button>
                <Button asChild size="lg" variant="outline">
                  <a href="#how">How it works</a>
                </Button>
              </div>
              <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted-foreground">
                {["Built for India-first workflows", "No invented facts or citations", "Decision support — not legal advice"].map((item) => (
                  <li key={item} className="flex items-center gap-2">
                    <CircleCheck className="size-4 text-success" aria-hidden="true" /> {item}
                  </li>
                ))}
              </ul>
            </div>

            <div className="relative" aria-label="Example outcome">
              <div className="rounded-2xl border border-border bg-card p-5 shadow-[0_24px_60px_-30px_rgba(10,61,145,0.35)]">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">Example outcome</p>
                  <span className="rounded-full bg-secondary px-2 py-0.5 text-xs font-medium text-navy">Pre-launch bakery</span>
                </div>
                <div className="mt-4 grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-[#f6f4ef] p-3">
                    <p className="text-xs text-muted-foreground">Contribution per loaf</p>
                    <p className="mt-1 text-2xl font-bold text-navy">₹20</p>
                    <p className="text-xs text-muted-foreground">₹40 price − ₹20 cost · 50%</p>
                  </div>
                  <div className="rounded-xl bg-[#f6f4ef] p-3">
                    <p className="text-xs text-muted-foreground">Break-even</p>
                    <p className="mt-1 text-2xl font-bold text-navy">41 loaves</p>
                    <p className="text-xs text-muted-foreground">₹805 fixed costs ÷ ₹20</p>
                  </div>
                </div>
                <div className="mt-3 space-y-2">
                  {[
                    { label: "FSSAI registration or licence", tag: "Mandatory — verified", tone: "bg-[#fdf0f0] text-[#9b1c1c]" },
                    { label: "GST registration", tag: "Conditional", tone: "bg-[#fff5e8] text-[#8a4b00]" },
                    { label: "Municipal trade licence", tag: "Needs confirmation", tone: "bg-[#fff5e8] text-[#8a4b00]" },
                  ].map((row) => (
                    <div key={row.label} className="flex items-center justify-between gap-3 rounded-lg border border-border px-3 py-2 text-sm">
                      <span className="truncate">{row.label}</span>
                      <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${row.tone}`}>{row.tag}</span>
                    </div>
                  ))}
                </div>
                <div className="mt-3 rounded-lg border border-dashed border-input p-3 text-sm">
                  <p className="font-medium text-navy">Days 1–30</p>
                  <p className="text-muted-foreground">Apply for FSSAI registration · Get three supplier quotes · Cost each product</p>
                </div>
                <p className="mt-3 text-[0.7rem] text-muted-foreground">Illustrative figures from the PRD example; your results come from your own inputs.</p>
              </div>
            </div>
          </div>
        </section>

        <section id="how" className="border-y border-border bg-card">
          <div className="mx-auto max-w-6xl px-5 py-14">
            <h2 className="text-2xl font-semibold sm:text-3xl">One connected workflow</h2>
            <p className="mt-2 max-w-2xl text-muted-foreground">Six specialist agents share one business profile; an orchestrator runs only what your question needs and saves every result.</p>
            <ol className="mt-8 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
              {LOOP.map((step, i) => (
                <li key={step} className="rounded-xl border border-border bg-background p-3">
                  <span className="text-xs font-semibold text-orange-text">0{i + 1}</span>
                  <p className="mt-1 font-semibold text-navy">{step}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-14">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature) => (
              <article key={feature.title} className="rounded-2xl border border-border bg-card p-5">
                <div className="grid size-10 place-items-center rounded-xl bg-secondary text-navy">
                  <feature.icon className="size-5" aria-hidden="true" />
                </div>
                <h3 className="mt-4 text-base font-semibold">{feature.title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{feature.body}</p>
              </article>
            ))}
          </div>
          <div className="mt-12 flex flex-col items-start justify-between gap-4 rounded-2xl bg-navy p-8 text-white sm:flex-row sm:items-center">
            <div>
              <h2 className="text-2xl font-semibold text-white">Ready to brief GuidAI on your business?</h2>
              <p className="mt-1 text-white/75">It takes about five minutes. You can correct anything before analysis runs.</p>
            </div>
            <Button asChild size="lg" variant="accent">
              <Link to={start}>
                Start now <ArrowRight />
              </Link>
            </Button>
          </div>
        </section>
      </main>
      <footer className="border-t border-border py-8 text-center text-xs text-muted-foreground">
        GuidAI — Understand. Analyze. Decide. Execute. Improve. Decision support only; not a substitute for legal, tax or financial professionals.
      </footer>
    </div>
  );
}
