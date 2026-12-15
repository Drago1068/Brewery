export type QuizQuestion = { id: string; topic: string; level: number; prompt: string; options: string[] };
export type Quiz = { quiz_version: string; topics: Record<string, string>; questions: QuizQuestion[] };
export type Review = { id: string; level: number; prompt: string; your_answer: string | null; correct_answer: string; explanation: string };
export type TopicResult = {
  topic: string;
  title: string;
  correct: number;
  out_of: number;
  level_reached: number;
  placement: string;
  next_step: string;
  review: Review[];
};
export type Placement = { id: string; created_at: string; overall_level: string; topic_results: TopicResult[] };

/** "I don't know" is sent as null so it never counts as a lucky guess. */
export const DONT_KNOW = -1;

export function toSubmission(choices: Record<string, number>): Record<string, number | null> {
  return Object.fromEntries(
    Object.entries(choices).map(([id, choice]) => [id, choice === DONT_KNOW ? null : choice]),
  );
}

export function unanswered(quiz: Quiz, choices: Record<string, number>): number {
  return quiz.questions.filter((q) => choices[q.id] === undefined).length;
}

/** Group questions by topic, keeping the API's topic order and easiest question first. */
export function byTopic(quiz: Quiz): [string, QuizQuestion[]][] {
  return Object.entries(quiz.topics).map(([topic, title]) => [
    title,
    quiz.questions.filter((q) => q.topic === topic).sort((a, b) => a.level - b.level),
  ]);
}
