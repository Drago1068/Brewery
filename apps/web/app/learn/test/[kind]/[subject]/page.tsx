"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { InfoTip } from "@/app/components/info-tip";
import type { Overview, TestKind } from "@/lib/academy";

import { TestRunner } from "../../../test-runner";
import { useAcademy } from "../../../use-academy";

const INTRO: Record<Exclude<TestKind, "lesson">, string> = {
  module: "Ten questions from the module's lessons, drawn new each time. Pass with 80%. If you already know this module, you can pass it without reading.",
  exam: "Three questions from every module, about 20 minutes. Pass with 75%. The result shows which modules to refresh.",
  review: "Questions you have seen before, the ones you waited longest for first.",
};

export default function TestPage() {
  const { kind, subject } = useParams<{ kind: Exclude<TestKind, "lesson">; subject: string }>();
  const { data } = useAcademy<Overview>("/academy");
  const moduleTitle = data?.modules.find((module) => module.id === subject)?.title;
  const title = kind === "exam" ? "Course exam" : kind === "review" ? "Review" : `${moduleTitle ?? "Module"} test`;
  return (
    <div className="page-shell compact-page learn-page">
      <p className="small"><Link href="/learn">Academy</Link></p>
      <h1>{title} {kind === "review" && <InfoTip topic="academyReview" label="review" />}</h1>
      <p className="muted">{INTRO[kind]}</p>
      <section className="card compact-card"><TestRunner kind={kind} subject={subject} /></section>
    </div>
  );
}
