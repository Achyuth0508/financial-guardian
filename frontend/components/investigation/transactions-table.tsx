"use client";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useEffect, useState } from "react";
import { Tag } from "@/components/fg/badges";
import { fmtDateTime, fmtMoney, fmtPct } from "@/lib/format";
import type { Explanation, Indicator, Transaction } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Flagged transactions with the evidence behind each flag. Rows are anchor targets (#txn-<id>) for citations. */
export function TransactionsTable({ txns, indicators }: { txns: Transaction[]; indicators?: Indicator[] }) {
  const [open, setOpen] = useState<number | null>(null);
  const [hash, setHash] = useState<string>("");
  useEffect(() => {
    const focus = () => {
      const h = window.location.hash;
      setHash(h);
      const id = Number(h.replace("#txn-", ""));
      if (id) {
        setOpen(id);
        setTimeout(() => document.getElementById(`txn-${id}`)?.scrollIntoView({ block: "center" }), 100);
      }
    };
    focus();
    window.addEventListener("hashchange", focus);
    return () => window.removeEventListener("hashchange", focus);
  }, []);

  return (
    <table className="table-dense w-full">
      <thead className="sticky top-0 z-10">
        <tr>
          <th className="w-6" /><th>Transaction</th><th>Time</th><th className="text-right">Amount</th><th>Counterparty</th>
          <th>Channel</th><th>Category</th><th>Rules</th><th className="text-right">Anomaly score</th><th className="text-right">Percentile</th>
        </tr>
      </thead>
      <tbody>
        {txns.map((t) => {
          const expl = indicators?.find((i) => i.transaction_id === t.id && i.source === "ml")?.evidence.explanation as Explanation[] | undefined;
          const ruleInd = indicators?.filter((i) => i.transaction_id === t.id && i.source === "rule") ?? [];
          const isOpen = open === t.id;
          return (
            <Fragment key={t.id}>
              <tr id={`txn-${t.id}`} onClick={() => setOpen(isOpen ? null : t.id)}
                className={cn("cursor-pointer", hash === `#txn-${t.id}` && "!bg-info/10")}>
                <td className="text-faint">{isOpen ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}</td>
                <td className="font-mono text-[11.5px]">{t.external_id}</td>
                <td className="text-muted">{fmtDateTime(t.ts)}</td>
                <td className="num text-right font-medium text-text-strong">{fmtMoney(t.amount, t.currency)}</td>
                <td>
                  <span className="max-w-[180px] truncate">{t.counterparty_name}</span>
                  {t.counterparty_on_watchlist && <Tag tone="risk" className="ml-1.5">Watchlist</Tag>}
                </td>
                <td className="uppercase text-muted">{t.channel}</td>
                <td className="text-muted">{t.category}</td>
                <td><div className="flex gap-1">{t.rule_ids.map((r) => <Tag key={r} className="font-mono">{r}</Tag>)}</div></td>
                <td className={cn("num text-right", t.is_anomaly ? "font-semibold text-info" : "text-muted")}>{t.anomaly_score?.toFixed(3) ?? "—"}</td>
                <td className="num text-right text-muted">{fmtPct(t.score_percentile)}</td>
              </tr>
              {isOpen && (
                <tr className="!bg-panel-2/60">
                  <td />
                  <td colSpan={9} className="!h-auto py-2 whitespace-normal">
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <div className="label-caps mb-1">Rule evidence</div>
                        {!indicators && t.rule_ids.length > 0 && <div className="text-text">Rules fired: {t.rule_ids.join(", ")}</div>}
                        {ruleInd.length === 0 && t.rule_ids.length === 0 && <div className="text-muted">No rule fired on this transaction.</div>}
                        {ruleInd.map((i) => (
                          <div key={i.id} className="mb-1"><span className="font-mono text-accent">{i.rule_id}</span> <span className="text-text">{i.detail}</span></div>
                        ))}
                      </div>
                      <div>
                        <div className="label-caps mb-1">Why the model flagged it (vs. training data)</div>
                        {!expl && <div className="text-muted">{!t.is_anomaly ? "Not flagged by the anomaly model." : !indicators ? "Flagged. The per-feature explanation is shown on the related investigation." : "No single feature stands out; the combination is unusual."}</div>}
                        {expl?.map((e) => (
                          <div key={e.feature} className="flex items-baseline gap-2">
                            <span className="text-text">{e.label}</span>
                            <span className="num text-muted">value {e.value} · training median {e.training_median} · {fmtPct(e.training_percentile, 1)} percentile</span>
                          </div>
                        ))}
                        <div className="mt-1 text-[10.5px] text-faint">An anomaly score measures statistical rarity. It is not evidence of wrongdoing.</div>
                      </div>
                    </div>
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </tbody>
    </table>
  );
}
