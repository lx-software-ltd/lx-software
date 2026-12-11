import { useMemo, useState } from "react";
import { getAdminApiErrorMessage } from "../../lib/apiAdminClient";
import {
  categoryLabel,
  draftFromItem,
  draftsDiffer,
  formatAddedBy,
  formatCalendarWhen,
  groupCalendarItems,
  type CalendarDraft,
  type CalendarItem,
  type CalendarList,
} from "../../lib/boardModel";
import { DRAFT_RECORD_ID } from "../../lib/expandedRecord";
import { useBoardCalendar } from "../../hooks/useBoardCalendar";
import { useExpandedRecord } from "../../hooks/useExpandedRecord";
import { useHydrateExpandedRecord } from "../../hooks/useHydrateExpandedRecord";
import {
  AdminCell,
  AdminCreateButton,
  AdminDataTable,
  AdminDataTableCellMeta,
  AdminDataTableEmptyRow,
  AdminEditorPanel,
  AdminField,
  AdminFieldGrid,
  AdminFilterBar,
  AdminFilterField,
  AdminKpi,
  AdminRecordTable,
  AdminRowActions,
  ConfirmDialog,
} from "../ui";

const COLUMNS = [
  { key: "tick", header: <span className="visually-hidden">Done</span> },
  { key: "activity", header: "Activity" },
  { key: "when", header: "When", priority: "secondary" as const },
  { key: "category", header: "Category", priority: "secondary" as const },
  { key: "added", header: "Added by", priority: "secondary" as const },
  { key: "ops", header: <span className="visually-hidden">Operations</span>, className: "text-end" },
];

function message(err: unknown): string | null {
  return getAdminApiErrorMessage(err) ?? (err instanceof Error ? err.message : null);
}

function CalendarEditor({
  item,
  today,
  categories,
  saving,
  error,
  onSave,
  onDirty,
  showBoardNotes = false,
}: {
  readonly item: CalendarItem | null;
  readonly today: string;
  readonly categories: readonly string[];
  readonly saving: boolean;
  readonly error: string | null;
  readonly onSave: (draft: CalendarDraft) => void;
  readonly onDirty?: (dirty: boolean) => void;
  readonly showBoardNotes?: boolean;
}) {
  const [initial] = useState(() => draftFromItem(item, today));
  const [draft, setDraft] = useState(initial);
  const set = (key: keyof CalendarDraft) => (event: { target: { value: string } }) => {
    const next = { ...draft, [key]: event.target.value };
    setDraft(next);
    onDirty?.(draftsDiffer(next, initial));
  };
  return (
    <AdminEditorPanel
      formId="calendar-editor"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(draft);
      }}
      submitLabel={item ? "Save" : "Add activity"}
      isSaving={saving}
      error={error}
    >
      <AdminFieldGrid columns={2}>
        <AdminField label="Title" htmlFor="cal-title" span={2}>
          <input id="cal-title" className="form-control form-control-sm" value={draft.title} onChange={set("title")} required minLength={3} />
        </AdminField>
        <AdminField label="When" htmlFor="cal-kind">
          <select id="cal-kind" className="form-select form-select-sm" value={draft.dueKind} onChange={set("dueKind")}>
            <option value="by">By</option>
            <option value="on">On</option>
          </select>
        </AdminField>
        <AdminField label="Date" htmlFor="cal-date">
          <input id="cal-date" type="date" className="form-control form-control-sm" value={draft.dueDate} onChange={set("dueDate")} required />
        </AdminField>
        <AdminField label="Time" htmlFor="cal-time">
          <input id="cal-time" type="time" className="form-control form-control-sm" value={draft.dueTime} onChange={set("dueTime")} />
        </AdminField>
        <AdminField label="Start date" htmlFor="cal-start">
          <input id="cal-start" type="date" className="form-control form-control-sm" value={draft.startDate} onChange={set("startDate")} disabled={draft.repeat !== "none"} />
        </AdminField>
        <AdminField label="Repeats" htmlFor="cal-repeat">
          <select id="cal-repeat" className="form-select form-select-sm" value={draft.repeat} onChange={set("repeat")}>
            <option value="none">Does not repeat</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
        </AdminField>
        <AdminField label="Repeat until" htmlFor="cal-until">
          <input id="cal-until" type="date" className="form-control form-control-sm" value={draft.repeatUntil} onChange={set("repeatUntil")} disabled={draft.repeat === "none"} />
        </AdminField>
        <AdminField label="Category" htmlFor="cal-category">
          <select id="cal-category" className="form-select form-select-sm" value={draft.category} onChange={set("category")}>
            {(categories.length ? categories : ["other"]).map((category) => (
              <option key={category} value={category}>{categoryLabel(category)}</option>
            ))}
          </select>
        </AdminField>
        <AdminField label="Minutes" htmlFor="cal-minutes">
          <input id="cal-minutes" inputMode="numeric" className="form-control form-control-sm" value={draft.minutes} onChange={set("minutes")} />
        </AdminField>
        <AdminField label="Detail" htmlFor="cal-detail" span={2}>
          <textarea id="cal-detail" className="form-control form-control-sm" rows={3} value={draft.detail} onChange={set("detail")} />
        </AdminField>
        <AdminField label="Note" htmlFor="cal-note" span={2}>
          <textarea id="cal-note" className="form-control form-control-sm" rows={2} value={draft.note} onChange={set("note")} />
        </AdminField>
      </AdminFieldGrid>
      {showBoardNotes && item && item.boardNotes.length > 0 ? (
        <div className="small mt-2">
          <div className="text-muted">Board notes</div>
          <ul className="mb-0 ps-3">
            {item.boardNotes.map((entry) => (
              <li key={`${entry.at}:${entry.by}:${entry.text}`}>{formatAddedBy(entry.by)}: {entry.text}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {item?.source ? <p className="small text-muted mb-0 mt-2">Source: {item.source}</p> : null}
    </AdminEditorPanel>
  );
}

export function BoardCalendarSection() {
  const calendar = useBoardCalendar();
  const data = calendar.list.data;
  const expanded = useExpandedRecord("activity");
  const [show, setShow] = useState<"open" | "done" | "all">("open");
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");
  const [duplicate, setDuplicate] = useState<CalendarItem | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);

  const items = useMemo(() => {
    const rows = data?.items ?? [];
    const text = query.trim().toLowerCase();
    return rows.filter((item) => {
      if (category && item.category !== category) return false;
      if (!text) return true;
      return `${item.title} ${item.detail}`.toLowerCase().includes(text);
    });
  }, [category, data?.items, query]);
  const groups = groupCalendarItems(items, show);
  const openId = expanded.expandedId;
  const editing = openId && openId !== DRAFT_RECORD_ID ? items.find((item) => item.itemId === openId) ?? data?.items.find((item) => item.itemId === openId) ?? null : null;
  const linked = openId && openId !== DRAFT_RECORD_ID ? data?.items.find((item) => item.itemId === openId) ?? null : null;
  useHydrateExpandedRecord({
    expandedId: openId,
    recordsReady: calendar.list.isSuccess,
    record: linked,
    apply: () => undefined,
    onMissing: () => expanded.request(null, false),
  });

  function tick(item: CalendarItem) {
    if (item.status === "dismissed") return;
    const occurrence = item.status === "done" ? "undo" : "done";
    calendar.update.mutate({ itemId: item.itemId, body: { occurrence, expectedDueDate: item.dueDate } });
  }

  function save(draft: CalendarDraft) {
    if (editing) {
      calendar.update.mutate(
        { itemId: editing.itemId, body: { ...draft, expectedDueDate: editing.dueDate } },
        { onSuccess: () => { setDirty(false); expanded.request(null, false); } },
      );
      return;
    }
    calendar.create.mutate(draft, {
      onSuccess: () => { setDirty(false); setDuplicate(null); expanded.request(null, false); },
    });
  }

  const error = message(calendar.list.error) ?? message(calendar.update.error) ?? message(calendar.create.error) ?? message(calendar.seed.error);
  return (
    <div className="d-flex flex-column gap-3">
      {data && data.seed.pending > 0 ? (
        <div className="alert alert-light border d-flex flex-wrap align-items-center justify-content-between gap-2 mb-0" role="status">
          <span>{data.seed.pending} planned activities not yet added</span>
          <button type="button" className="btn btn-sm btn-primary" disabled={calendar.seed.isPending} onClick={() => calendar.seed.mutate()}>
            {calendar.seed.isPending ? "Adding…" : "Add them"}
          </button>
        </div>
      ) : null}
      {(data?.weekCut ?? []).length > 0 ? (
        <div className="alert alert-light border mb-0" role="status">
          Cut to fit this week: {(data?.weekCut ?? []).join(", ")}
        </div>
      ) : null}
      {(data?.overdueGiveDate ?? []).length > 0 ? (
        <div className="alert alert-light border mb-0" role="status">
          More than a week overdue, give a date: {(data?.overdueGiveDate ?? []).join(", ")}
        </div>
      ) : null}
      {(data?.needsEstimate ?? []).length > 0 ? (
        <div className="alert alert-light border mb-0" role="status">
          Needs a minute estimate: {(data?.needsEstimate ?? []).join(", ")}
        </div>
      ) : null}
      <div className="admin-kpi-row">
        <AdminKpi label="Overdue" value={data?.counts.overdue ?? "—"} />
        <AdminKpi label="Today" value={data?.counts.today ?? "—"} />
        <AdminKpi label="Next 7 days" value={data?.counts.week ?? "—"} />
        <AdminKpi label="Done this week" value={data?.counts.doneThisWeek ?? "—"} />
      </div>
      {error ? <div className="alert alert-danger py-2 mb-0" role="alert">{error}</div> : null}
      <AdminRecordTable
        label="Calendar"
        filters={
          <AdminFilterBar
            create={<AdminCreateButton label="New activity" onClick={() => { setDuplicate(null); expanded.request(DRAFT_RECORD_ID, dirty, () => setDirty(false)); }} />}
          >
            <AdminFilterField label="Filter" htmlFor="cal-search">
              <input id="cal-search" className="form-control form-control-sm" placeholder="Search activities" value={query} onChange={(event) => setQuery(event.target.value)} />
            </AdminFilterField>
            <AdminFilterField label="Show" htmlFor="cal-show">
              <select id="cal-show" className="form-select form-select-sm" value={show} onChange={(event) => setShow(event.target.value as "open" | "done" | "all")}>
                <option value="open">Open</option>
                <option value="done">Done</option>
                <option value="all">All</option>
              </select>
            </AdminFilterField>
            <AdminFilterField label="Category" htmlFor="cal-filter-category">
              <select id="cal-filter-category" className="form-select form-select-sm" value={category} onChange={(event) => setCategory(event.target.value)}>
                <option value="">All categories</option>
                {(data?.options.categories ?? []).map((value) => (
                  <option key={value} value={value}>{categoryLabel(value)}</option>
                ))}
              </select>
            </AdminFilterField>
          </AdminFilterBar>
        }
      >
        <AdminDataTable columns={COLUMNS} bare>
          {calendar.list.isLoading ? <AdminDataTableEmptyRow colSpan={6} message="Loading activities…" /> : null}
          {!calendar.list.isLoading && groups.length === 0 ? <AdminDataTableEmptyRow colSpan={6} message="Nothing due in this view." /> : null}
          {groups.map((group) => (
            <GroupRows
              key={group.bucket}
              label={group.label}
              items={group.items}
              list={data}
              openId={openId}
              saving={calendar.update.isPending || calendar.create.isPending}
              error={message(calendar.update.error) ?? message(calendar.create.error)}
              onToggle={(item) => expanded.toggle(item.itemId, dirty, () => setDirty(false), () => setDirty(false))}
              onTick={tick}
              onSkip={(item) => calendar.update.mutate({ itemId: item.itemId, body: { occurrence: "skip", expectedDueDate: item.dueDate } })}
              onUndo={(item) => calendar.update.mutate({ itemId: item.itemId, body: { occurrence: "undo", expectedDueDate: item.dueDate } })}
              onDismiss={(item) => calendar.update.mutate({ itemId: item.itemId, body: { status: "dismissed" } })}
              onReopen={(item) => calendar.update.mutate({ itemId: item.itemId, body: { status: "open" } })}
              onDuplicate={(item) => { setDuplicate(item); expanded.request(DRAFT_RECORD_ID, dirty, () => setDirty(false)); }}
              onDelete={setDeleteId}
              onSave={save}
              onDirty={setDirty}
            />
          ))}
          {openId === DRAFT_RECORD_ID ? (
            <DraftCalendarRow
              duplicate={duplicate}
              today={data?.today ?? ""}
              categories={data?.options.categories ?? []}
              saving={calendar.create.isPending}
              error={message(calendar.create.error)}
              onSave={save}
              onDirty={setDirty}
            />
          ) : null}
        </AdminDataTable>
      </AdminRecordTable>
      <ConfirmDialog
        open={expanded.confirmOpen}
        title="Discard unsaved changes?"
        body="The open activity has edits that are not saved."
        confirmLabel="Discard"
        tone="danger"
        onConfirm={() => { setDirty(false); expanded.acceptPending(); }}
        onCancel={expanded.cancelPending}
      />
      <ConfirmDialog
        open={deleteId !== null}
        title="Delete this activity?"
        body="This removes it from the calendar. A planned activity is not added again."
        confirmLabel="Delete"
        tone="danger"
        confirmBusy={calendar.remove.isPending}
        onConfirm={() => {
          if (!deleteId) return;
          calendar.remove.mutate(deleteId, { onSuccess: () => { setDeleteId(null); if (openId === deleteId) expanded.request(null, false); } });
        }}
        onCancel={() => setDeleteId(null)}
      />
    </div>
  );
}

function GroupRows({
  label, items, list, openId, saving, error, onToggle, onTick, onSkip, onUndo, onDismiss, onReopen, onDuplicate, onDelete, onSave, onDirty,
}: {
  readonly label: string;
  readonly items: readonly CalendarItem[];
  readonly list: CalendarList | undefined;
  readonly openId: string | null;
  readonly saving: boolean;
  readonly error: string | null;
  readonly onToggle: (item: CalendarItem) => void;
  readonly onTick: (item: CalendarItem) => void;
  readonly onSkip: (item: CalendarItem) => void;
  readonly onUndo: (item: CalendarItem) => void;
  readonly onDismiss: (item: CalendarItem) => void;
  readonly onReopen: (item: CalendarItem) => void;
  readonly onDuplicate: (item: CalendarItem) => void;
  readonly onDelete: (itemId: string) => void;
  readonly onSave: (draft: CalendarDraft) => void;
  readonly onDirty: (dirty: boolean) => void;
}) {
  return (
    <>
      <tbody className="admin-record-group">
        <tr><td colSpan={6} className="admin-table-group">{label}</td></tr>
      </tbody>
      {items.map((item) => (
        <CalendarRow
          key={item.itemId}
          item={item}
          list={list}
          expanded={openId === item.itemId}
          saving={saving}
          error={error}
          onToggle={() => onToggle(item)}
          onTick={() => onTick(item)}
          onSkip={() => onSkip(item)}
          onUndo={() => onUndo(item)}
          onDismiss={() => onDismiss(item)}
          onReopen={() => onReopen(item)}
          onDuplicate={() => onDuplicate(item)}
          onDelete={() => onDelete(item.itemId)}
          onSave={onSave}
          onDirty={onDirty}
        />
      ))}
    </>
  );
}

(GroupRows as { recordGroup?: boolean }).recordGroup = true;

function DraftCalendarRow({
  duplicate, today, categories, saving, error, onSave, onDirty,
}: {
  readonly duplicate: CalendarItem | null;
  readonly today: string;
  readonly categories: readonly string[];
  readonly saving: boolean;
  readonly error: string | null;
  readonly onSave: (draft: CalendarDraft) => void;
  readonly onDirty: (dirty: boolean) => void;
}) {
  return (
    <tbody className="admin-record-group">
      <tr className="admin-row-detail-framed">
        <td colSpan={6} className="p-0">
          <div className="admin-expand is-open"><div className="admin-expand-inner p-3">
            <CalendarEditor
              key={duplicate?.itemId ?? "new"}
              item={duplicate}
              today={today}
              categories={categories}
              saving={saving}
              error={error}
              onSave={onSave}
              onDirty={onDirty}
            />
          </div></div>
        </td>
      </tr>
    </tbody>
  );
}

(DraftCalendarRow as { recordGroup?: boolean }).recordGroup = true;

function CalendarRow({
  item, list, expanded, saving, error, onToggle, onTick, onSkip, onUndo, onDismiss, onReopen, onDuplicate, onDelete, onSave, onDirty,
}: {
  readonly item: CalendarItem;
  readonly list: CalendarList | undefined;
  readonly expanded: boolean;
  readonly saving: boolean;
  readonly error: string | null;
  readonly onToggle: () => void;
  readonly onTick: () => void;
  readonly onSkip: () => void;
  readonly onUndo: () => void;
  readonly onDismiss: () => void;
  readonly onReopen: () => void;
  readonly onDuplicate: () => void;
  readonly onDelete: () => void;
  readonly onSave: (draft: CalendarDraft) => void;
  readonly onDirty: (dirty: boolean) => void;
}) {
  return (
    <tbody className="admin-record-group">
      <tr
        className={expanded ? "admin-expand-summary admin-row-framed" : "admin-expand-summary"}
        tabIndex={0}
        aria-expanded={expanded}
        onClick={onToggle}
        onKeyDown={(event) => {
          if (event.target !== event.currentTarget) return;
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          onToggle();
        }}
      >
        <AdminCell column="tick">
          <button
            type="button"
            className={`btn btn-sm ${item.status === "done" ? "btn-success" : "btn-outline-secondary"}`}
            aria-pressed={item.status === "done"}
            aria-label={`Done: ${item.title}`}
            disabled={item.status === "dismissed"}
            onClick={(event) => { event.stopPropagation(); onTick(); }}
          >
            <i className="bi bi-check-lg" aria-hidden="true" />
          </button>
        </AdminCell>
        <AdminCell column="activity">
          {item.title}
          <AdminDataTableCellMeta>
            {formatCalendarWhen(item)} · {categoryLabel(item.category)} · {formatAddedBy(item.addedBy)}
          </AdminDataTableCellMeta>
        </AdminCell>
        <AdminCell column="when">{formatCalendarWhen(item)}</AdminCell>
        <AdminCell column="category">{categoryLabel(item.category)}</AdminCell>
        <AdminCell column="added">{formatAddedBy(item.addedBy)}</AdminCell>
        <AdminCell column="ops">
          <AdminRowActions
            actions={[
              { id: "skip", label: "Skip this time", iconClassName: "bi bi-skip-forward", onClick: onSkip, hidden: item.repeat === "none" || item.status !== "open" },
              { id: "undo", label: "Undo last tick", iconClassName: "bi bi-arrow-counterclockwise", onClick: onUndo, hidden: item.history.length === 0 && item.status !== "done" },
              { id: "dismiss", label: "Dismiss", iconClassName: "bi bi-x-circle", onClick: onDismiss, hidden: item.status !== "open" },
              { id: "reopen", label: "Reopen", iconClassName: "bi bi-arrow-repeat", onClick: onReopen, hidden: item.status === "open" },
              { id: "duplicate", label: "Duplicate", iconClassName: "bi bi-copy", onClick: onDuplicate },
              { id: "delete", label: "Delete", iconClassName: "bi bi-trash", onClick: onDelete, danger: true },
            ]}
          />
        </AdminCell>
      </tr>
      {expanded ? (
        <tr className="admin-row-detail-framed">
          <td colSpan={6} className="p-0">
            <div className="admin-expand is-open" onClick={(event) => event.stopPropagation()}>
              <div className="admin-expand-inner p-3">
                <CalendarEditor
                  key={item.itemId + item.updatedAt}
                  item={item}
                  today={list?.today ?? item.dueDate}
                  categories={list?.options.categories ?? []}
                  saving={saving}
                  error={error}
                  onSave={onSave}
                  onDirty={onDirty}
                  showBoardNotes
                />
              </div>
            </div>
          </td>
        </tr>
      ) : null}
    </tbody>
  );
}
