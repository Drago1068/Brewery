"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { CommentItem } from "@/app/components/comment-item";
import { ApiError, apiFetch } from "@/lib/api";
import type { Me } from "@/lib/brewery";
import { byPage, onCommentsChange, openCount, type Comment } from "@/lib/comments";

/** Every comment in the open brewery, by the screen it was written on. */
export default function CommentsPage() {
  const router = useRouter();
  const [me, setMe] = useState<Me>();
  const [comments, setComments] = useState<Comment[]>();
  const [showDone, setShowDone] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = () => apiFetch<Comment[]>("/comments").then(setComments).catch((reason: Error) => {
      if (reason instanceof ApiError && reason.status === 401) router.replace("/login");
      else setError(reason.message);
    });
    apiFetch<Me>("/auth/me").then(setMe).catch(() => undefined);
    void load();
    return onCommentsChange(load);
  }, [router]);

  const shown = comments?.filter((comment) => showDone || !comment.done) ?? [];
  const done = comments ? comments.length - openCount(comments) : 0;

  return (
    <div className="page-shell compact-page">
      <div className="list-head"><h1>Comments</h1>
        {done > 0 && <button type="button" className="tool-button" aria-pressed={showDone} onClick={() => setShowDone(!showDone)}>{showDone ? "Hide done" : `Show done (${done})`}</button>}
      </div>
      {error && <div className="alert error" role="alert">{error}</div>}
      {!comments && !error && <p className="muted">Loading comments…</p>}
      {comments && !shown.length && <p className="muted">{comments.length ? "Every comment is done." : "No comments yet. Press Comment at the top of any screen to write one."}</p>}
      {me && byPage(shown).map((group) => (
        <section key={group.page} className="card compact-card settings-group">
          <h2 className="compact-title"><Link href={group.page}>{group.title}</Link></h2>
          <ul className="comment-list">{group.comments.map((comment) => <CommentItem key={comment.id} comment={comment} reviewer={me.is_reviewer} />)}</ul>
        </section>
      ))}
    </div>
  );
}
