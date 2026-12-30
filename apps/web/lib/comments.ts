export type Comment = {
  id: string; created_at: string; author: string; page: string; page_title: string; body: string; done: boolean; can_delete: boolean;
};

/** The list and the button on each screen both show comments, so each tells the other to ask again. */
const CHANGED = "brewing:comments";
export const commentsChanged = () => window.dispatchEvent(new Event(CHANGED));
export function onCommentsChange(listener: () => void): () => void {
  window.addEventListener(CHANGED, listener);
  return () => window.removeEventListener(CHANGED, listener);
}

export const openCount = (comments: Comment[]) => comments.filter((comment) => !comment.done).length;

export const commentDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

/** Newest comment first, with the comments on one screen kept together. */
export function byPage(comments: Comment[]): { page: string; title: string; comments: Comment[] }[] {
  const pages = new Map<string, { page: string; title: string; comments: Comment[] }>();
  for (const comment of comments) {
    const group = pages.get(comment.page);
    if (group) group.comments.push(comment);
    else pages.set(comment.page, { page: comment.page, title: comment.page_title, comments: [comment] });
  }
  return [...pages.values()];
}
