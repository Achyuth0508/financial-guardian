import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ActionDialog } from "@/components/fg/action-dialog";
import { PriorityBar, StatusBadge } from "@/components/fg/badges";
import { CaseTable } from "@/components/fg/case-table";
import { fmtCountdown, fmtDuration, fmtPct } from "@/lib/format";
import type { CaseListItem } from "@/lib/types";

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

describe("format helpers", () => {
  it("counts down to a real deadline and marks overdue", () => {
    const now = Date.parse("2026-12-01T00:00:00Z");
    expect(fmtCountdown("2026-12-01T05:30:00Z", now)).toMatchObject({ text: "5h 30m", overdue: false });
    expect(fmtCountdown("2026-11-30T23:00:00Z", now)).toMatchObject({ text: "-1h 00m", overdue: true });
  });
  it("formats durations and missing values honestly", () => {
    expect(fmtDuration(null)).toBe("—");
    expect(fmtDuration(0.01)).toBe("1 min");
    expect(fmtDuration(5)).toBe("5.0 h");
    expect(fmtPct(null)).toBe("—");
  });
});

describe("badges", () => {
  it("truncates priority so 69.9 never displays as a high-band 70", () => {
    render(<PriorityBar score={69.9} risk="elevated" />);
    expect(screen.getByText("69")).toBeInTheDocument();
  });
  it("labels statuses", () => {
    render(<StatusBadge status="awaiting_human_review" />);
    expect(screen.getByText("Awaiting Review")).toBeInTheDocument();
  });
});

const item = (ref: string, prio: number): CaseListItem => ({
  id: prio, case_ref: ref, review_type: "Transaction Monitoring", title: "t", status: "new", priority_score: prio,
  risk_category: "high", assignee: null, created_at: "2026-11-01T00:00:00Z", updated_at: "2026-11-01T00:00:00Z",
  indicator_count: 2, sla_due_at: null,
  customer: { id: 1, external_ref: "CUST-1", full_name: "X", segment: "retail", country: "GB", risk_rating: "low" },
});

describe("CaseTable", () => {
  it("toggles sort direction and reports row clicks", () => {
    const onSort = vi.fn();
    const onRow = vi.fn();
    render(<CaseTable items={[item("FG-1", 90), item("FG-2", 50)]} sort="priority_desc" onSort={onSort} onRowClick={onRow} />);
    fireEvent.click(screen.getByRole("button", { name: /priority/i }));
    expect(onSort).toHaveBeenCalledWith("priority_asc");
    fireEvent.click(screen.getByText("FG-2"));
    expect(onRow).toHaveBeenCalledWith(expect.objectContaining({ case_ref: "FG-2" }));
  });
});

describe("ActionDialog", () => {
  const outcomes = { no_further_action: "No further action" };

  it("cannot be confirmed without a reason", () => {
    render(<ActionDialog caseRef="FG-1" action="escalate" outcomes={outcomes} open onOpenChange={() => {}} onDone={() => {}} />);
    const confirm = screen.getByRole("button", { name: /confirm/i });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "Multiple high-severity hits" } });
    expect(confirm).toBeEnabled();
  });

  it("requires an outcome for approval even with a reason", () => {
    render(<ActionDialog caseRef="FG-1" action="approve" outcomes={outcomes} open onOpenChange={() => {}} onDone={() => {}} />);
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "Explained by payroll" } });
    expect(screen.getByRole("button", { name: /confirm/i })).toBeDisabled();
    expect(screen.getByText(/recorded under your name/i)).toBeInTheDocument();
  });
});

describe("AI report pieces", () => {
  it("shows coverage as evidence measures and marks missing values as n/a, never as 0%", async () => {
    const { CoverageMeters } = await import("@/components/agent/agent-report");
    render(<CoverageMeters coverage={{
      findings_supported: { value: 0.8, detail: "4 of 5" }, indicator_coverage: { value: null, detail: "none" },
      policy_support: { value: 1, detail: "2 of 2" }, data_consistency: { value: 0.25, detail: "1 of 4" },
      invalid_citations: 1, note: "",
    } as never} />);
    expect(screen.getByText("80%")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.queryByText("0%")).not.toBeInTheDocument();
  });
  it("renders a cited ref the run never produced as an invalid (struck) chip, and a real one as a link", async () => {
    const { RefChip } = await import("@/components/agent/ref-chip");
    const { TooltipProvider } = await import("@/components/ui/tooltip");
    render(<TooltipProvider>
      <RefChip refId="TXN:FAKE" caseRef="FG-1" />
      <RefChip refId="TXN:T1" caseRef="FG-1" ev={{ kind: "transaction", label: "T1", data: {}, text: null, link: { type: "transaction", external_id: "T1", id: 5 } }} />
    </TooltipProvider>);
    expect(screen.getByText("TXN:FAKE").className).toContain("line-through");
    expect(screen.getByText("TXN:T1").closest("a")).toHaveAttribute("href", "/investigations/FG-1#txn-5");
  });
});
