import type { InfoKey } from "./info";

export type LessonStatus = "new" | "started" | "done" | "updated";
export type LessonBrief = {
  id: string;
  module_id: string;
  title: string;
  minutes: number;
  level: number;
  audience: string;
  own: boolean;
  status: LessonStatus;
};
export type Score = { correct: number; out_of: number; percent: number; passed: boolean; taken_at: string };
export type AcademyModule = { id: string; title: string; summary: string; audience: string; lessons: LessonBrief[]; test: Score | null; skills: number; skills_shown: number };
export type Overview = {
  modules: AcademyModule[];
  exam: Score | null;
  review_due: number;
  retention: { percent: number; asked: number } | null;
  placement: { level: string; taken_at: string } | null;
  next: (LessonBrief & { module_title: string; why: string }) | null;
  news: LessonBrief[];
  can_see_team: boolean;
};
export type LessonDetail = LessonBrief & {
  module_title: string;
  body: string;
  takeaways: string[];
  home: string | null;
  pro: string | null;
  practice: { text: string; href: string | null } | null;
  sources: { title: string; url: string | null }[];
  checked: string | null;
  revision: number;
  score: Score | null;
  next: { id: string; title: string } | null;
};
export type TestKind = "lesson" | "module" | "exam" | "review";
export type AskedQuestion = { id: string; module_title: string; prompt: string; options: { key: number; text: string }[] };
export type AcademyTest = { kind: TestKind; subject: string; title: string; pass_percent: number; questions: AskedQuestion[] };
export type TestResult = Score & {
  kind: TestKind;
  subject: string;
  pass_percent: number;
  results: { id: string; lesson_id: string; lesson_title: string; prompt: string; correct: boolean; your_answer: string | null; right_answer: string; explanation: string }[];
  by_module: { id: string; title: string; correct: number; out_of: number }[];
};
export type SuggestedLesson = LessonBrief & { why: string; takeaways: string[] };
export type TeamMember = {
  id: string;
  name: string;
  lessons_done: number;
  lessons: number;
  modules_passed: string[];
  modules: number;
  skills_shown: number;
  skills: number;
  exam: Score | null;
  retention: { percent: number; asked: number } | null;
  review_due: number;
  last_active: string | null;
};
export type OwnQuestion = { number: number | null; prompt: string; options: string[]; answer: number; explanation: string };
export type OwnLesson = {
  id: string;
  module_id: string;
  title: string;
  body: string;
  source_title: string | null;
  source_url: string | null;
  questions: OwnQuestion[];
};

export type SignOff = { id: string; shown_on: string; signed_by: string; note: string | null; can_withdraw: boolean };
export type Skill = { id: string; title: string; look_for: string[]; sign_off: SignOff | null };
/** One person's practical skills, and what the person looking at them may do. */
export type SkillsPage = {
  person: { id: string; name: string };
  is_me: boolean;
  can_sign: boolean;
  /** Who can sign off this person's skills. */
  signers: string[];
  /** Everyone in the brewery; empty for someone who can't sign off. */
  people: { id: string; name: string }[];
  modules: { id: string; title: string; audience: string; skills: Skill[] }[];
};

export const skillsHref = (personId?: string) => `/learn/skills${personId ? `?person=${personId}` : ""}`;

/** "Ivan", "Ivan or Noah", "Ivan, Noah or Sam". */
export function anyOf(names: string[]): string {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} or ${names[names.length - 1]}`;
}

export const LEVELS: Record<number, string> = { 1: "Basics", 2: "Intermediate", 3: "Advanced" };
export const STATUS_LABEL: Record<LessonStatus, string> = { new: "", started: "Try again", done: "Done", updated: "Updated" };
export const lessonHref = (id: string) => `/learn/lesson/${encodeURIComponent(id)}`;

/** Lesson totals for the top of the Academy. An updated lesson was learned once, so it counts. */
export function progressOf(modules: AcademyModule[]) {
  const lessons = modules.flatMap((module) => module.lessons);
  return {
    done: lessons.filter((lesson) => lesson.status === "done" || lesson.status === "updated").length,
    lessons: lessons.length,
    passed: modules.filter((module) => module.test?.passed).length,
    modules: modules.length,
    skillsShown: modules.reduce((sum, module) => sum + module.skills_shown, 0),
    skills: modules.reduce((sum, module) => sum + module.skills, 0),
  };
}

/** Whether there is anything to reset. */
export function hasProgress(data: Pick<Overview, "modules" | "exam" | "placement" | "review_due">): boolean {
  return data.exam !== null || data.placement !== null || data.review_due > 0
    || data.modules.some((module) => module.test !== null || module.lessons.some((lesson) => lesson.status !== "new"));
}

/** Where a half-finished test is kept in this browser tab. */
export const openTestKey = (kind: TestKind, subject: string) => `${OPEN_TEST}${kind}:${subject}`;
const OPEN_TEST = "academy-test:";

export function forgetOpenTests(storage: Storage) {
  Object.keys(storage).filter((key) => key.startsWith(OPEN_TEST)).forEach((key) => storage.removeItem(key));
}

/** Modules with only the lessons whose title matches; a module whose own title matches keeps all. */
export function findLessons(modules: AcademyModule[], search: string): AcademyModule[] {
  const words = search.trim().toLowerCase();
  if (!words) return modules;
  return modules
    .map((module) => (`${module.title} ${module.summary}`.toLowerCase().includes(words)
      ? module
      : { ...module, lessons: module.lessons.filter((lesson) => lesson.title.toLowerCase().includes(words)) }))
    .filter((module) => module.lessons.length > 0);
}

export type Block =
  | { kind: "p"; text: string }
  | { kind: "heading"; text: string }
  | { kind: "formula"; text: string }
  | { kind: "ul" | "ol"; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] };

/** Lesson text to blocks: blank lines split paragraphs; "- ", "1. " and "| a | b |" lines make lists and tables,
 * "### " a heading and "~ " a formula on its own line. */
export function parseBody(body: string): Block[] {
  const blocks: Block[] = [];
  let open = false; // whether the next plain line continues the last paragraph
  for (const raw of body.split("\n")) {
    const line = raw.trim();
    const last = blocks[blocks.length - 1];
    if (!line) { open = false; continue; }
    const own = /^(###|~)\s+(.*)$/.exec(line);
    if (own) {
      blocks.push({ kind: own[1] === "~" ? "formula" : "heading", text: own[2] });
      open = false;
      continue;
    }
    const item = /^(?:(-)|\d+\.)\s+(.*)$/.exec(line);
    if (item) {
      const kind = item[1] ? "ul" : "ol";
      if (last?.kind === kind) last.items.push(item[2]);
      else blocks.push({ kind, items: [item[2]] });
      open = false;
    } else if (line.startsWith("|")) {
      const cells = line.replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim());
      if (cells.every((cell) => /^:?-+:?$/.test(cell))) continue; // the rule under a Markdown header
      if (last?.kind === "table" && open) last.rows.push(cells);
      else blocks.push({ kind: "table", head: cells, rows: [] });
      open = true;
    } else if (last?.kind === "p" && open) {
      last.text += ` ${line}`;
    } else {
      blocks.push({ kind: "p", text: line });
      open = true;
    }
  }
  return blocks;
}

/** Splits **bold** and *italic* out of a line of text. */
export function inline(text: string): { text: string; style?: "bold" | "italic" }[] {
  return text
    .split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/)
    .filter(Boolean)
    .map((part) => (part.startsWith("**") && part.endsWith("**") && part.length > 4
      ? { text: part.slice(2, -2), style: "bold" as const }
      : part.startsWith("*") && part.endsWith("*") && part.length > 2
        ? { text: part.slice(1, -1), style: "italic" as const }
        : { text: part }));
}

/** Lesson behind each (i) button, for "Learn more in the Academy". */
export const LESSON_FOR: Partial<Record<InfoKey, string>> = {
  style: "design-target",
  target: "design-target",
  boil: "boil-why",
  attenuation: "ferm-stages",
  og: "process-math",
  fg: "ferm-stages",
  abv: "process-math",
  alcohol: "process-math",
  ibu: "hops-bitterness",
  srm: "malt-specialty",
  bugu: "design-balance",
  share: "design-balance",
  mash: "mash-enzymes",
  mashPh: "water-ph",
  fermentation: "ferm-control",
  carbonation: "finish-carb",
  regulator: "finish-carb",
  priming: "finish-carb",
  starter: "yeast-reuse",
  viability: "yeast-reuse",
  pitchRate: "yeast-pitch",
  water: "water-adjust",
  salts: "water-adjust",
  refractometer: "process-measure",
  hydrometer: "process-measure",
  gravityReading: "process-measure",
  dilution: "process-math",
  efficiency: "mash-mill",
  sparge: "mash-lauter",
  mashOutOptional: "mash-lauter",
  tilt: "new-sensors",
  fermentForecast: "ferm-stages",
  tastings: "sensory-taste",
  addTasting: "sensory-taste",
  plannedVsActual: "improve-troubleshoot",
  diagnosis: "improve-troubleshoot",
  experiments: "improve-experiment",
  qaPanels: "sensory-panel",
  qaResult: "sensory-panel",
  experimentTasters: "sensory-panel",
};
