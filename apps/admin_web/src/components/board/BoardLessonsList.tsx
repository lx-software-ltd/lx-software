import { useState } from "react";
import type { BoardLesson } from "../../lib/boardModel";
import { DateTimeDisplay } from "../ui";
import { BoardCopyableId } from "./BoardCopyableId";

function undoOpen(lesson: BoardLesson): boolean {
  if (!lesson.undoUntil) return false;
  const until = Date.parse(lesson.undoUntil);
  return Number.isFinite(until) && until > Date.now();
}

export type BoardLessonsListProps = {
  readonly lessons: readonly BoardLesson[];
  readonly isMutating?: boolean;
  readonly errorMessage?: string | null;
  readonly onConfirm: (lessonId: string, instruction?: string) => void;
  readonly onDismiss: (lessonId: string) => void;
};

export function BoardLessonsList({
  lessons,
  isMutating,
  errorMessage,
  onConfirm,
  onDismiss,
}: BoardLessonsListProps) {
  const [editId, setEditId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const pending = lessons.filter((l) => !l.confirmed && !l.dismissed);
  const confirmed = lessons.filter((l) => l.confirmed && !l.dismissed);

  return (
    <section className="card shadow-sm mb-4">
      <div className="card-body">
        <h3 className="h6">Lessons</h3>
        <p className="small text-muted">
          A rejection proposes a lesson. A merged rule goes live if you do not veto it within 48 hours.
          A new live rule keeps an undo link for its first week.
        </p>
        {pending.length === 0 && confirmed.length === 0 ? (
          <p className="small text-muted mb-0">No lessons yet.</p>
        ) : null}
        {pending.map((lesson) => (
          <div key={lesson.lessonId} id={`board-lesson-${lesson.lessonId}`} className="border rounded p-2 mb-2">
            <div className="small text-muted d-flex flex-wrap align-items-center gap-2">
              <BoardCopyableId id={lesson.lessonId} noun="Lesson" full />
              <span>{lesson.kind} · {lesson.subject || "unscoped"} · {lesson.classKey}</span>
            </div>
            <div className="small">{lesson.what}</div>
            {lesson.vetoUntil ? (
              <div className="small text-muted">
                Veto by <DateTimeDisplay iso={lesson.vetoUntil} />
              </div>
            ) : null}
            {editId === lesson.lessonId ? (
              <textarea className="form-control form-control-sm mt-2" rows={2} value={draft} onChange={(ev) => setDraft(ev.target.value)} />
            ) : (
              <div className="mt-1">{lesson.instruction}</div>
            )}
            <div className="mt-2 d-flex gap-2">
              <button
                type="button"
                className="btn btn-sm btn-primary"
                disabled={isMutating}
                onClick={() => {
                  onConfirm(lesson.lessonId, editId === lesson.lessonId ? draft : undefined);
                  setEditId(null);
                }}
              >
                Confirm
              </button>
              <button
                type="button"
                className="btn btn-sm btn-outline-secondary"
                onClick={() => {
                  setEditId(lesson.lessonId);
                  setDraft(lesson.instruction);
                }}
              >
                Edit
              </button>
              {lesson.vetoUntil ? (
                <button type="button" className="btn btn-sm btn-outline-danger" disabled={isMutating} onClick={() => onDismiss(lesson.lessonId)}>
                  Veto
                </button>
              ) : (
                <button type="button" className="btn btn-sm btn-link" disabled={isMutating} onClick={() => onDismiss(lesson.lessonId)}>
                  Dismiss
                </button>
              )}
            </div>
          </div>
        ))}
        {confirmed.length > 0 ? (
          <details className="mt-2">
            <summary className="small">Confirmed ({confirmed.length})</summary>
            <ul className="small mb-0 mt-2">
              {confirmed.map((lesson) => (
                <li key={lesson.lessonId}>
                  <BoardCopyableId id={lesson.lessonId} noun="Lesson" compact /> {lesson.instruction}
                  {undoOpen(lesson) ? (
                    <button type="button" className="btn btn-sm btn-link" disabled={isMutating} onClick={() => onDismiss(lesson.lessonId)}>
                      Undo
                    </button>
                  ) : null}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
        {errorMessage ? <div className="small text-danger mt-2">{errorMessage}</div> : null}
      </div>
    </section>
  );
}
