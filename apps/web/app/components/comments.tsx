"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { apiFetch } from "@/lib/api";
import { onBreweriesChange, type Me } from "@/lib/brewery";
import { commentsChanged, onCommentsChange, openCount, type Comment } from "@/lib/comments";

import { CommentItem } from "./comment-item";

/** The Comment button in the header of every screen, and the panel with that screen's comments. */
export function Comments() {
  const path = usePathname() ?? "/";
  if (path.startsWith("/login")) return null;
  // A new screen starts with a closed panel and its own comments.
  return <PageComments key={path} path={path} />;
}

function PageComments({ path }: { path: string }) {
  const [me, setMe] = useState<Me>();
  const [comments, setComments] = useState<Comment[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const load = () => apiFetch<Me>("/auth/me").then(setMe).catch(() => undefined);
    void load();
    return onBreweriesChange(load);
  }, []);

  const load = useCallback(
    () => apiFetch<Comment[]>(`/comments?page=${encodeURIComponent(path)}`).then(setComments).catch(() => undefined),
    [path],
  );
  useEffect(() => { void load(); return onCommentsChange(load); }, [load]);

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError("");
    try {
      const heading = document.querySelector("main h1")?.textContent?.trim() || document.title || path;
      await apiFetch("/comments", {
        method: "POST",
        body: JSON.stringify({ page: path, page_title: heading.slice(0, 200), body: new FormData(form).get("body") }),
      });
      form.reset();
      commentsChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the comment");
    } finally {
      setBusy(false);
    }
  }

  if (!me) return null;
  const open = openCount(comments);

  return (
    <div className="comments">
      {me.is_reviewer && <span className="review-badge">Review only</span>}
      <button type="button" className="tool-button" aria-label={`Comments on this page${open ? `, ${open} open` : ""}`} onClick={() => dialog.current?.showModal()}>
        Comment{open > 0 && <span className="comment-count">{open}</span>}
      </button>
      <dialog ref={dialog} className="comment-panel" aria-label="Comments on this page" onClick={(event) => { if (event.target === dialog.current) dialog.current?.close(); }}>
        <div className="comment-body">
          <div className="list-head"><h2 className="compact-title">Comments on this page</h2>
            <button type="button" className="tool-button" onClick={() => dialog.current?.close()}>Close</button></div>
          <form onSubmit={add}>
            <label htmlFor="new-comment">What do you think?</label>
            <textarea id="new-comment" name="body" required maxLength={4000} rows={4} placeholder="What works, what doesn't, what you would change" />
            <button type="submit" className="primary" disabled={busy}>{busy ? "Saving…" : "Add comment"}</button>
          </form>
          {error && <div className="alert error" role="alert">{error}</div>}
          {comments.length > 0 && <ul className="comment-list">{comments.map((comment) => <CommentItem key={comment.id} comment={comment} reviewer={me.is_reviewer} />)}</ul>}
          <Link href="/comments" onClick={() => dialog.current?.close()}>All comments</Link>
        </div>
      </dialog>
    </div>
  );
}
