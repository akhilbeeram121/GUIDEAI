import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import type { Evidence } from "@/lib/types";
import { EvidenceList, SourceChip } from "./Evidence";
import { Callout, EmptyState, ErrorState, LoadingBlock, PageHeader } from "./States";
import { ReportStatusBadge, StatusBadge } from "./StatusBadge";

const evidence: Evidence = {
  id: "e1",
  source_title: "[Demo] Bakery demand in Vijayawada",
  url: "https://example.org/demo/bakery-demand",
  publisher: "",
  source_type: "industry_report",
  excerpt: "Demand for fresh bread is steady.",
  accessed_at: "2026-12-18T09:00:00Z",
  published_at: "",
  geographic_relevance: "city",
  confidence: "medium",
  limitations: "Demo fixture; not real research.",
  is_demo: true,
};

describe("StatusBadge", () => {
  it("shows the status as text (never colour alone)", () => {
    render(<StatusBadge status="running" />);
    const badge = screen.getByText("Running");
    expect(badge).toHaveAttribute("data-status", "running");
    expect(badge.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("falls back to Not started for unknown statuses", () => {
    render(<StatusBadge status="mystery" />);
    expect(screen.getByText("Not started")).toBeInTheDocument();
  });

  it("maps report statuses onto execution statuses", () => {
    render(
      <>
        <ReportStatusBadge status="complete" />
        <ReportStatusBadge status="needs_input" />
      </>,
    );
    expect(screen.getByText("Completed")).toBeInTheDocument();
    expect(screen.getByText("Needs input")).toBeInTheDocument();
  });
});

describe("state components", () => {
  it("EmptyState renders its title, description and action", async () => {
    const onClick = vi.fn();
    render(<EmptyState title="No reports yet" description="Run an analysis to create one." action={<button onClick={onClick}>Run analysis</button>} />);
    expect(screen.getByRole("heading", { name: "No reports yet" })).toBeInTheDocument();
    expect(screen.getByText("Run an analysis to create one.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("ErrorState announces the error and offers a retry", async () => {
    const onRetry = vi.fn();
    render(<ErrorState error={new ApiError(503, [{ code: "unavailable", message: "Search is temporarily unavailable." }])} onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Search is temporarily unavailable.");
    await userEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("ErrorState hides the retry button when there is nothing to retry", () => {
    render(<ErrorState error={new Error("Boom")} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("LoadingBlock is a polite live region with a readable label", () => {
    render(<LoadingBlock label="Loading reports" rows={2} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading reports…");
  });

  it("Callout uses alert only for danger", () => {
    render(
      <>
        <Callout tone="danger" title="Run failed">
          Retry later.
        </Callout>
        <Callout title="Note">Informational.</Callout>
      </>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Run failed");
    expect(screen.getByRole("note")).toHaveTextContent("Informational.");
  });

  it("PageHeader renders a single h1 with actions", () => {
    render(<PageHeader title="Financials" description="Your numbers" actions={<button>Add</button>} />);
    expect(screen.getByRole("heading", { level: 1, name: "Financials" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add" })).toBeInTheDocument();
  });
});

describe("evidence", () => {
  it("lists sources with demo labelling, safe external links and access dates", () => {
    render(<EvidenceList items={[evidence]} />);
    const link = screen.getByRole("link", { name: /bakery demand in vijayawada/i });
    expect(link).toHaveAttribute("href", "https://example.org/demo/bakery-demand");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("Demo data")).toBeInTheDocument();
    expect(screen.getByText(/accessed 18 Dec 2026/)).toBeInTheDocument();
    expect(screen.getByText("“Demand for fresh bread is steady.”")).toBeInTheDocument();
  });

  it("says plainly when no sources were used", () => {
    render(<EvidenceList items={[]} />);
    expect(screen.getByText("No external sources were used.")).toBeInTheDocument();
  });

  it("SourceChip falls back to the host name when the publisher is unknown", () => {
    render(<SourceChip evidence={evidence} index={2} />);
    const chip = screen.getByRole("link");
    expect(chip).toHaveTextContent("[2]");
    expect(chip).toHaveTextContent("example.org");
    expect(chip).toHaveTextContent("(opens in a new tab)");
  });
});
