import { RESULT_LABEL, resultTone, type QaKind, type QaSummary } from "@/lib/qa";

/** A coloured badge for a panel's result: pass, fail, different, no difference. */
export function QaResultBadge({ kind, summary }: { kind: QaKind; summary: QaSummary }) {
  return <span className={`qa-result ${resultTone(kind, summary.result)}`}>{RESULT_LABEL[summary.result]}</span>;
}
