"use client";

import { useState } from "react";

import { apiFetch } from "@/lib/api";
import { commentDate, commentsChanged, type Comment } from "@/lib/comments";

/** One comment. The brewer marks it done; its writer or the brewer can delete it. */
export function CommentItem({ comment, reviewer }: { comment: Comment; reviewer: boolean }) {
  const [error, setError] = useState("");
  const [sure, setSure] = useState(false);

  async function send(init: RequestInit) {
    setError("");
    try {
      await apiFetch(`/comments/${comment.id}`, init);
      commentsChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save");
    }
  }

  return (
    <li className={comment.done ? "comment done" : "comment"}>
      <span className="small muted"><strong>{comment.author}</strong> · {commentDate(comment.created_at)}{comment.done && " · Done"}</span>
      <p>{comment.body}</p>
      <span className="access-actions">
        {!reviewer && <button type="button" className="tool-button" onClick={() => void send({ method: "PATCH", body: JSON.stringify({ done: !comment.done }) })}>{comment.done ? "Open again" : "Mark done"}</button>}
        {comment.can_delete && !sure && <button type="button" className="tool-button" onClick={() => setSure(true)}>Delete</button>}
        {sure && <button type="button" className="tool-button danger" onClick={() => void send({ method: "DELETE" })}>Delete for good</button>}
        {sure && <button type="button" className="tool-button" onClick={() => setSure(false)}>Keep</button>}
      </span>
      {error && <div className="alert error" role="alert">{error}</div>}
    </li>
  );
}
