import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleHelp, LoaderCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { FieldError } from "@/components/ui/label";
import { keys } from "@/hooks/queries";
import { api, ApiError, errorMessage } from "@/lib/api";
import { money } from "@/lib/format";
import { MODULE_LABELS } from "@/lib/labels";
import type { Assumption, MissingInput } from "@/lib/types";

interface MappedAssumption {
  kind: "assumption";
  category: "price" | "variable_cost" | "volume" | "fixed_cost" | "startup_cost";
  product: string;
  label: string;
  unit: string;
  placeholder: string;
}

interface MappedProfileFact {
  kind: "fact";
  field: string;
  placeholder: string;
}

type QuestionMapping = MappedAssumption | MappedProfileFact;

const PROFILE_FACT_PREFIXES = new Set([
  "activity.primary",
  "activity.detail",
  "location.city",
  "location.state",
  "location.country",
  "budget.amount",
  "budget.currency",
  "products",
  "stage",
  "premises.status",
  "premises.size_sqft",
  "team.size",
  "target_customers",
]);

function extractVolumeUnit(question: string): string {
  const match = question.match(/how many\s+([a-z][a-z -]{1,24}?)\s+(?:of\s+|do\s+you)/i);
  if (match?.[1]) {
    return `${match[1].trim().toLowerCase()} per month`;
  }
  return "units per month";
}

function mapQuestion(item: MissingInput): QuestionMapping | null {
  const field = item.field || "";
  if (field === "price" || field.startsWith("price:")) {
    const product = field.includes(":") ? field.slice(6).trim() : "";
    return {
      kind: "assumption",
      category: "price",
      product,
      label: product ? `Selling price — ${product}` : "Selling price",
      unit: "per unit",
      placeholder: "e.g. 250",
    };
  }
  if (field === "variable_cost" || field.startsWith("variable_cost:")) {
    const product = field.includes(":") ? field.slice("variable_cost:".length).trim() : "";
    return {
      kind: "assumption",
      category: "variable_cost",
      product,
      label: product ? `Variable cost — ${product}` : "Variable cost",
      unit: "per unit",
      placeholder: "e.g. 130",
    };
  }
  if (field === "volume" || field.startsWith("volume:")) {
    const product = field.includes(":") ? field.slice("volume:".length).trim() : "";
    return {
      kind: "assumption",
      category: "volume",
      product,
      label: product ? `Expected monthly volume — ${product}` : "Expected monthly volume",
      unit: extractVolumeUnit(item.question),
      placeholder: "e.g. 600",
    };
  }
  if (field === "fixed_costs" || field === "fixed_cost") {
    return {
      kind: "assumption",
      category: "fixed_cost",
      product: "",
      label: "Monthly fixed costs",
      unit: "per month",
      placeholder: "e.g. 45000",
    };
  }
  if (field === "startup_costs" || field === "startup_cost") {
    return {
      kind: "assumption",
      category: "startup_cost",
      product: "",
      label: "One-time startup costs",
      unit: "one time",
      placeholder: "e.g. 200000",
    };
  }
  if (PROFILE_FACT_PREFIXES.has(field)) {
    return {
      kind: "fact",
      field,
      placeholder: field.startsWith("budget.") ? "e.g. 200000" : "Enter value",
    };
  }
  return null;
}

function findMatchingAssumption(assumptions: Assumption[], mapped: MappedAssumption): Assumption | undefined {
  const targetProduct = mapped.product.trim().toLowerCase();
  const byLabel = assumptions.find(
    (a) => a.category === mapped.category && a.label.trim().toLowerCase() === mapped.label.trim().toLowerCase(),
  );
  if (byLabel) return byLabel;
  if (mapped.category === "price" || mapped.category === "volume") {
    return assumptions.find(
      (a) => a.category === mapped.category && (a.product || "").trim().toLowerCase() === targetProduct,
    );
  }
  const sameCategory = assumptions.filter(
    (a) => a.category === mapped.category && (a.product || "").trim().toLowerCase() === targetProduct,
  );
  return sameCategory.length === 1 ? sameCategory[0] : undefined;
}

function QuestionRow({
  businessId,
  currency,
  item,
  assumptions,
  onSaved,
}: {
  businessId: string;
  currency: string;
  item: MissingInput;
  assumptions: Assumption[];
  onSaved?: () => void;
}) {
  const queryClient = useQueryClient();
  const mapped = mapQuestion(item);
  const existing = mapped?.kind === "assumption" ? findMatchingAssumption(assumptions, mapped) : undefined;
  const [value, setValue] = useState(existing ? String(Number(existing.amount)) : "");
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | undefined>();

  useEffect(() => {
    if (!dirty && existing) {
      setValue(String(Number(existing.amount)));
    }
  }, [existing, dirty]);

  const save = useMutation({
    mutationFn: async (raw: string) => {
      if (!mapped) throw new Error("This field must be updated manually.");
      if (mapped.kind === "assumption") {
        const cleaned = raw.replace(/,/g, "").trim();
        const parsed = Number(cleaned);
        if (!cleaned || Number.isNaN(parsed) || parsed < 0) {
          throw new Error("Enter a valid number (zero or more).");
        }
        const body = {
          category: mapped.category,
          label: mapped.label,
          product: mapped.product,
          amount: cleaned,
          unit: mapped.unit,
          source_type: "user_provided",
          source_note: "Added to answer analysis missing input",
        };
        if (existing) {
          return api<Assumption>(`/assumptions/${existing.id}/`, { method: "PATCH", body });
        }
        return api<Assumption>(`/businesses/${businessId}/assumptions/`, { method: "POST", body });
      }
      const trimmed = raw.trim();
      if (!trimmed) throw new Error("Enter a value before saving.");
      const factValue = mapped.field === "products" || mapped.field === "target_customers"
        ? trimmed.split(",").map((s) => s.trim()).filter(Boolean)
        : mapped.field === "team.size"
          ? Number.parseInt(trimmed, 10)
          : trimmed;
      return api(`/businesses/${businessId}/`, { method: "PATCH", body: { facts: { [mapped.field]: factValue } } });
    },
    onSuccess: () => {
      setDirty(false);
      setError(undefined);
      queryClient.invalidateQueries({ queryKey: keys.assumptions(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.business(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.overview(businessId) });
      queryClient.invalidateQueries({ queryKey: keys.runs(businessId) });
      toast.success(existing ? "Saved value updated" : "Saved to your business profile inputs");
      onSaved?.();
    },
    onError: (e) => {
      const msg = e instanceof ApiError ? Object.values(e.fieldErrors())[0] ?? e.message : errorMessage(e);
      setError(msg);
    },
  });

  const inputId = `missing-input-${item.field.replace(/[^a-zA-Z0-9_-]/g, "-")}`;
  const isSaved = !!existing;
  const savedText = existing
    ? mapped?.kind === "assumption" && mapped.category === "volume"
      ? `${Number(existing.amount).toLocaleString("en-IN")} ${existing.unit}`
      : `${money(existing.amount, currency, { decimals: 0 })} ${existing.unit}`
    : null;

  return (
    <li className="rounded-lg bg-[#fff8ee] p-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="font-medium">{item.question}</p>
          <p className="text-xs text-muted-foreground">
            {MODULE_LABELS[item.module ?? ""] ?? item.module} · {item.why}
          </p>
        </div>
        {isSaved && savedText ? (
          <Badge tone="success" className="shrink-0">
            <CheckCircle2 className="size-3.5" aria-hidden="true" /> Saved: {savedText}
          </Badge>
        ) : null}
      </div>
      {mapped ? (
        <form
          className="mt-2.5 flex flex-col gap-2 sm:flex-row sm:items-center"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(value);
          }}
        >
          <label htmlFor={inputId} className="sr-only">
            {item.question}
          </label>
          <Input
            id={inputId}
            inputMode={mapped.kind === "assumption" || mapped.field === "budget.amount" || mapped.field === "team.size" ? "decimal" : undefined}
            placeholder={mapped.placeholder}
            value={value}
            onChange={(e) => {
              setDirty(true);
              setValue(e.target.value);
            }}
            aria-invalid={!!error}
            aria-describedby={error ? `${inputId}-error` : undefined}
            className="bg-card sm:max-w-xs"
          />
          {mapped.kind === "assumption" ? (
            <span className="text-xs text-muted-foreground">{mapped.unit}</span>
          ) : null}
          <Button type="submit" size="sm" disabled={save.isPending}>
            {save.isPending ? <LoaderCircle className="animate-spin" /> : null}
            {isSaved ? "Update" : "Save"}
          </Button>
        </form>
      ) : null}
      <FieldError id={`${inputId}-error`} message={error} />
    </li>
  );
}

export function MissingInputsCard({
  businessId,
  currency,
  questions,
  assumptions = [],
  title = "Information needed to continue",
  description = "Add these values directly below. They are saved to your business profile inputs so GuidAI uses them in analysis and chat.",
  footer,
  onSaved,
}: {
  businessId: string;
  currency: string;
  questions: MissingInput[];
  assumptions?: Assumption[];
  title?: string;
  description?: string;
  footer?: ReactNode;
  onSaved?: () => void;
}) {
  if (!questions.length) return null;
  return (
    <Card className="p-5">
      <h2 className="flex items-center gap-2 text-base font-semibold">
        <CircleHelp className="size-5" aria-hidden="true" /> {title}
      </h2>
      {description ? <p className="mt-1 text-xs text-muted-foreground">{description}</p> : null}
      <ul className="mt-3 space-y-2.5 text-sm">
        {questions.map((q, i) => (
          <QuestionRow
            key={`${q.field}-${q.module ?? i}`}
            businessId={businessId}
            currency={currency}
            item={q}
            assumptions={assumptions}
            onSaved={onSaved}
          />
        ))}
      </ul>
      {footer ? <div className="mt-3 flex flex-wrap gap-2">{footer}</div> : null}
    </Card>
  );
}
