import { useState } from "react";
import { AdminEditorSection, DateTimeDisplay } from "../ui";
import { BoardModelFields } from "./BoardModelFields";
import {
  formatUsageCost,
  MEETING_MODE_LABELS,
  memberLabel,
  catalogDraft,
  DEFAULT_BOARD_BOUNDARIES,
  dmarcDraft,
  inboundIgnoreDraft,
  inboundIgnoreText,
  staffDraft,
  type BoardBoundaries,
  type BoardMeetingMode,
  type BoardMember,
  type BoardOverview,
  type BoardSettings,
} from "../../lib/boardModel";
import {
  BOARD_CATALOG_LAUNCH_LISTING_TARGET,
  BOARD_MAX_DAILY_BUDGET_USD,
  BOARD_STAFF_DAILY_BUDGET_DEFAULT_USD,
  BOARD_STAFF_MAX_RUNNING_TASKS_DEFAULT,
} from "../../lib/contracts/generated";

/** Matches `normalize_staff_config` in `board_store.py`. */
const STAFF_MAX_RUNNING_TASKS_CAP = 20;
const STAFF_DAILY_BUDGET_MAX_USD = 100;
/** Matches `clamp_weekly` in `board_targets.py`. A blank field omits the key, which the server stores as 15. */
const QUALIFIED_PER_WEEK_MAX = 500;

function qualifiedPerWeek(settings: BoardSettings): number | "" {
  const targets = settings.boundaries?.outreach?.targets;
  if (!targets || typeof targets !== "object") return "";
  const raw = (targets as { qualifiedPerWeek?: unknown }).qualifiedPerWeek;
  return typeof raw === "number" && Number.isFinite(raw) ? raw : "";
}

function withQualifiedPerWeek(current: BoardSettings, value: number | undefined): BoardBoundaries {
  const boundaries: BoardBoundaries = current.boundaries ?? DEFAULT_BOARD_BOUNDARIES;
  const outreach = { ...(boundaries.outreach ?? {}) };
  const previous = outreach.targets;
  const targets: Record<string, unknown> =
    previous && typeof previous === "object" ? { ...(previous as Record<string, unknown>) } : {};
  if (value === undefined) delete targets.qualifiedPerWeek;
  else targets.qualifiedPerWeek = value;
  return { ...boundaries, outreach: { ...outreach, targets } };
}

function phase2Of(settings: BoardSettings) {
  return {
    minutesPerWeek: settings.phase2?.minutesPerWeek ?? 600,
    headlineFromTemplate: settings.phase2?.headlineFromTemplate ?? false,
    pausedDuties: [...(settings.phase2?.pausedDuties ?? ["target-qualify"])],
    memoMail: settings.phase2?.memoMail ?? false,
    memoModel: settings.phase2?.memoModel ?? false,
    decisionRights: { ...(settings.phase2?.decisionRights ?? {}) },
  };
}

export type BoardSettingsCardProps = {
  readonly overview: BoardOverview;
  readonly members: readonly BoardMember[];
  readonly isSaving: boolean;
  readonly errorMessage?: string | null;
  readonly onSave: (patch: Partial<BoardSettings>) => void;
  readonly onRefreshRepo: () => void;
  readonly isRefreshingRepo: boolean;
  readonly refreshRepoError?: string | null;
};

export function BoardSettingsCard({
  overview,
  members,
  isSaving,
  errorMessage,
  onSave,
  onRefreshRepo,
  isRefreshingRepo,
  refreshRepoError,
}: BoardSettingsCardProps) {
  const { settings } = overview;
  const [draft, setDraft] = useState<BoardSettings>(settings);
  const [minutesText, setMinutesText] = useState(String(phase2Of(settings).minutesPerWeek));
  const [senderDomains, setSenderDomains] = useState((settings.dmarc?.knownSenderDomains ?? []).join(", "));
  const [ignoreLines, setIgnoreLines] = useState(inboundIgnoreText(settings));

  const isDirty = JSON.stringify(draft) !== JSON.stringify(settings);

  return (
    <AdminEditorSection
      title="Settings"
      description="Schedule, defaults, what the board is allowed to read, models and the daily spend cap."
      footer={
        <>
          <button type="button" className="btn btn-primary" disabled={!isDirty || isSaving} onClick={() => onSave(draft)}>
            {isSaving ? "Saving…" : "Save settings"}
          </button>
          {settings.updatedAt ? (
            <span className="small text-muted">
              Saved <DateTimeDisplay iso={settings.updatedAt} />
            </span>
          ) : null}
          {errorMessage ? <span className="small text-danger">{errorMessage}</span> : null}
        </>
      }
    >
      <div className="row g-4">
        <div className="col-12 col-lg-6" data-settings-column="general">
          <h3 className="h6">Scheduled stand-ups</h3>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-schedule-morning"
              checked={draft.schedule.morningEnabled}
              onChange={(ev) => setDraft((d) => ({ ...d, schedule: { ...d.schedule, morningEnabled: ev.target.checked } }))}
            />
            <label className="form-check-label" htmlFor="board-schedule-morning">
              Every day at 06:00 HKT. Monday is the strategy review.
            </label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-schedule-evening"
              checked={draft.schedule.eveningEnabled}
              onChange={(ev) => setDraft((d) => ({ ...d, schedule: { ...d.schedule, eveningEnabled: ev.target.checked } }))}
            />
            <label className="form-check-label" htmlFor="board-schedule-evening">Also at 18:00 HKT</label>
          </div>
          <div className="form-text">Scheduled meetings use the default format and chair below and skip when the budget is exhausted.</div>

          <h3 className="h6 mt-4">This week</h3>
          <label className="form-label small" htmlFor="board-founder-minutes">Founder minutes</label>
          <input
            id="board-founder-minutes"
            className="form-control form-control-sm"
            type="number"
            min={0}
            max={10080}
            value={minutesText}
            onChange={(ev) => {
              const raw = ev.target.value;
              setMinutesText(raw);
              if (raw === "") return;
              const parsed = Number(raw);
              if (!Number.isFinite(parsed)) return;
              setDraft((current) => ({
                ...current,
                phase2: { ...phase2Of(current), minutesPerWeek: parsed },
              }));
            }}
          />
          <div className="form-text">600 is the cap. 0 clears it, and the board stops cutting the queue.</div>
          <div className="form-check form-switch mt-2">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-headline-template"
              checked={phase2Of(draft).headlineFromTemplate}
              onChange={(ev) =>
                setDraft((current) => ({
                  ...current,
                  phase2: { ...phase2Of(current), headlineFromTemplate: ev.target.checked },
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-headline-template">
              Use the template headline <span className="text-muted small">(off until you have compared it for a week)</span>
            </label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-pause-qualify"
              checked={phase2Of(draft).pausedDuties.includes("target-qualify")}
              onChange={(ev) =>
                setDraft((current) => {
                  const rest = phase2Of(current).pausedDuties.filter((duty) => duty !== "target-qualify");
                  return {
                    ...current,
                    phase2: {
                      ...phase2Of(current),
                      pausedDuties: ev.target.checked ? [...rest, "target-qualify"] : rest,
                    },
                  };
                })
              }
            />
            <label className="form-check-label" htmlFor="board-pause-qualify">Pause prospect qualification</label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-memo-mail"
              checked={phase2Of(draft).memoMail}
              onChange={(ev) =>
                setDraft((current) => ({
                  ...current,
                  phase2: { ...phase2Of(current), memoMail: ev.target.checked },
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-memo-mail">
              Send the 250-word memo at 07:30 <span className="text-muted small">(off: keep today&apos;s digest)</span>
            </label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-memo-model"
              checked={phase2Of(draft).memoModel}
              onChange={(ev) =>
                setDraft((current) => ({
                  ...current,
                  phase2: { ...phase2Of(current), memoModel: ev.target.checked },
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-memo-model">
              Draft the memo with the memo model{" "}
              <span className="text-muted small">(off: keep today&apos;s stored lines)</span>
            </label>
          </div>

          <h3 className="h6 mt-4">Defaults</h3>
          <div className="row g-2">
            <div className="col-6">
              <label className="form-label small" htmlFor="board-default-mode">Format</label>
              <select
                id="board-default-mode"
                className="form-select form-select-sm"
                value={draft.defaultMode}
                onChange={(ev) => setDraft((d) => ({ ...d, defaultMode: ev.target.value as BoardMeetingMode }))}
              >
                {(Object.keys(MEETING_MODE_LABELS) as BoardMeetingMode[]).map((m) => (
                  <option key={m} value={m}>{MEETING_MODE_LABELS[m]}</option>
                ))}
              </select>
            </div>
            <div className="col-6">
              <label className="form-label small" htmlFor="board-default-chair">Chair</label>
              <select
                id="board-default-chair"
                className="form-select form-select-sm"
                value={draft.defaultChair}
                onChange={(ev) => setDraft((d) => ({ ...d, defaultChair: ev.target.value }))}
              >
                {members.map((m) => (
                  <option key={m.id} value={m.id}>{memberLabel(members, m.id)}</option>
                ))}
              </select>
            </div>
          </div>

          <h3 className="h6 mt-4">Context the board may read</h3>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-share-finance"
              checked={draft.shareFinanceSummary}
              onChange={(ev) => setDraft((d) => ({ ...d, shareFinanceSummary: ev.target.checked }))}
            />
            <label className="form-check-label" htmlFor="board-share-finance">
              Finance summary <span className="text-muted small">(aggregated totals only from the Siu Tin Dei and LX Software books)</span>
            </label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-share-repo"
              checked={draft.shareRepoSnapshot}
              disabled={!overview.repoSnapshotEnabled}
              onChange={(ev) => setDraft((d) => ({ ...d, shareRepoSnapshot: ev.target.checked }))}
            />
            <label className="form-check-label" htmlFor="board-share-repo">
              Repository snapshot <span className="text-muted small">({overview.repo}: README, docs, open issues, recent commits, CI)</span>
            </label>
          </div>
          {!overview.repoSnapshotEnabled ? (
            <div className="form-text">
              The repository snapshot is unavailable on this stack.
            </div>
          ) : (
            <div className="small text-muted mt-1 d-flex flex-wrap gap-2 align-items-center">
              {overview.repoSnapshot ? (
                <span>
                  Snapshot from <DateTimeDisplay iso={overview.repoSnapshot.fetchedAt} /> · {overview.repoSnapshot.openIssuesCount} open issues ·{" "}
                  {overview.repoSnapshot.docs.length} docs · {overview.repoSnapshot.chars.toLocaleString()} chars
                </span>
              ) : (
                <span>No snapshot yet.</span>
              )}
              <button type="button" className="btn btn-sm btn-outline-secondary" disabled={isRefreshingRepo} onClick={onRefreshRepo}>
                {isRefreshingRepo ? "Refreshing…" : "Refresh now"}
              </button>
              {refreshRepoError ? <span className="text-danger">{refreshRepoError}</span> : null}
            </div>
          )}
          <div className="form-text">
            The snapshot is a once-a-day summary. Live lookups (issues, CI, files, security alerts) are governed per member under Tools &amp; permissions above.
          </div>

          <BoardModelFields draft={draft} overview={overview} setDraft={setDraft} />
          <div className="form-text">
            Leave blank to use the stack defaults. Requests are routed only to providers that do not retain prompts.
            If a model is rate-limited upstream (common for DeepSeek shared pools), the board automatically tries
            the other board models, then openai/gpt-4.1-mini and anthropic/claude-sonnet-4.
          </div>


          <h3 className="h6 mt-4">Daily budget</h3>
          <div className="input-group input-group-sm board-budget-input">
            <span className="input-group-text">US$</span>
            <input
              type="number"
              className="form-control"
              min={0}
              max={BOARD_MAX_DAILY_BUDGET_USD}
              step={0.5}
              value={draft.dailyBudgetUsd}
              aria-label="Daily budget in USD"
              onChange={(ev) => setDraft((d) => ({ ...d, dailyBudgetUsd: Number(ev.target.value) }))}
            />
            <span className="input-group-text">/ day</span>
          </div>
          <div className="form-text">
            Spent today: {formatUsageCost(overview.usageToday.cost)} over {overview.usageToday.calls ?? 0} calls. Chats and meetings are refused once the cap is reached (resets at midnight UTC). Set 0 to disable the cap.
          </div>
          {overview.usageToday.external ? (
            <div className="form-text">
              External APIs: {overview.usageToday.external.searchCalls} web searches today · Meta ads{" "}
              {formatUsageCost(overview.usageToday.external.metaAdsMonthUsd)} this month
            </div>
          ) : null}
        </div>

        <div className="col-12 col-lg-6" data-settings-column="operations">
          <h3 className="h6">Staff and daily review</h3>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-staff-enabled"
              checked={Boolean(draft.staff?.enabled)}
              disabled={Boolean(settings.staff?.disabledReason)}
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  staff: staffDraft(d, { enabled: ev.target.checked }),
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-staff-enabled">
              Enable staff tasks
            </label>
          </div>
          {settings.staff?.disabledReason ? (
            <div className="form-text text-danger" id="board-staff-disabled-reason">
              Staff is disabled: {settings.staff.disabledReason}. Reset the budget breaker from the review page before turning staff back on.
            </div>
          ) : null}
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-duties-enabled"
              checked={Boolean(draft.staff?.dutiesEnabled)}
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  staff: staffDraft(d, { dutiesEnabled: ev.target.checked }),
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-duties-enabled">
              Run scheduled seat duties
            </label>
          </div>

          <h3 className="h6 mt-4">Partnerships</h3>
          <div>
            <label className="form-label small" htmlFor="board-qualified-per-week">
              Qualified partnerships per week
            </label>
            <input
              id="board-qualified-per-week"
              type="number"
              min={0}
              max={QUALIFIED_PER_WEEK_MAX}
              className="form-control form-control-sm"
              placeholder="15"
              value={qualifiedPerWeek(draft)}
              onChange={(ev) => {
                const raw = ev.target.value;
                if (raw.trim() === "") {
                  setDraft((d) => ({ ...d, boundaries: withQualifiedPerWeek(d, undefined) }));
                  return;
                }
                const next = Number(raw);
                if (!Number.isFinite(next) || next < 0 || next > QUALIFIED_PER_WEEK_MAX) return;
                setDraft((d) => ({ ...d, boundaries: withQualifiedPerWeek(d, Math.round(next)) }));
              }}
            />
            <div className="form-text">
              The digest shows this number after the slash. Leave blank to use 15. 0 turns the daily qualify task off.
            </div>
          </div>

          <h3 className="h6 mt-4">Catalog</h3>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-catalog-auto-import"
              checked={Boolean(draft.catalog?.autoImport)}
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  catalog: catalogDraft(d, { autoImport: ev.target.checked }),
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-catalog-auto-import">
              Auto-import validated catalog sheets (24 h hold)
            </label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-catalog-micro-batch"
              checked={draft.catalog?.microBatchEnabled !== false}
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  catalog: catalogDraft(d, { microBatchEnabled: ev.target.checked }),
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-catalog-micro-batch">
              Run 3-per-district catalog micro-batch (pause while bulk import fills the catalog)
            </label>
          </div>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-catalog-enrich"
              checked={draft.catalog?.enrichEnabled !== false}
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  catalog: catalogDraft(d, { enrichEnabled: ev.target.checked }),
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-catalog-enrich">
              Run catalog describe
            </label>
          </div>
          <div className="mt-2">
            <label className="form-label small" htmlFor="board-catalog-launch-target">
              Launch listing target
            </label>
            <input
              id="board-catalog-launch-target"
              type="number"
              min={0}
              max={100000}
              className="form-control form-control-sm"
              placeholder={String(BOARD_CATALOG_LAUNCH_LISTING_TARGET)}
              value={draft.catalog?.launchListingTarget ?? ""}
              onChange={(ev) => {
                const raw = ev.target.value;
                if (raw.trim() === "") {
                  setDraft((d) => {
                    const catalog = { ...catalogDraft(d, {}) };
                    delete catalog.launchListingTarget;
                    return { ...d, catalog };
                  });
                  return;
                }
                const next = Number(raw);
                if (!Number.isFinite(next) || next < 0 || next > 100000) return;
                setDraft((d) => ({
                  ...d,
                  catalog: catalogDraft(d, { launchListingTarget: Math.round(next) }),
                }));
              }}
            />
            <div className="form-text">
              Leave blank to use the default ({BOARD_CATALOG_LAUNCH_LISTING_TARGET}). Auto-import stops when
              venue-linked providers reach this number. Providers with no venue do not count.
            </div>
          </div>
          <div className="mt-2">
            <label className="form-label small" htmlFor="board-inbound-ignore">
              Instagram, Page and mail senders to ignore
            </label>
            <textarea
              id="board-inbound-ignore"
              className="form-control form-control-sm"
              rows={4}
              value={ignoreLines}
              onChange={(ev) => {
                const text = ev.target.value;
                setIgnoreLines(text);
                setDraft((d) => ({
                  ...d,
                  boundaries: {
                    ...(d.boundaries ?? {}),
                    inboundIgnore: inboundIgnoreDraft(text, d),
                  } as BoardSettings["boundaries"],
                }));
              }}
            />
            <div className="form-text">
              One sender per line. A line starting with @ is an Instagram handle, including a handle with a dot. A line with a name before @ is an email. Any other line is a Page or sender name. Phones and sender ids already stored are kept. The built-in list still applies.
            </div>
          </div>
          <div className="row g-2 mt-2">
            <div className="col-6">
              <label className="form-label small" htmlFor="board-staff-max-running">
                Concurrent tasks
              </label>
              <input
                id="board-staff-max-running"
                type="number"
                className="form-control form-control-sm"
                min={1}
                max={STAFF_MAX_RUNNING_TASKS_CAP}
                step={1}
                value={draft.staff?.maxRunningTasks ?? BOARD_STAFF_MAX_RUNNING_TASKS_DEFAULT}
                onChange={(ev) =>
                  setDraft((d) => ({
                    ...d,
                    staff: staffDraft(d, { maxRunningTasks: Number(ev.target.value) }),
                  }))
                }
              />
              <div className="form-text">
                How many staff tasks may run at once (1–{STAFF_MAX_RUNNING_TASKS_CAP}). Extra work stays queued until a slot frees.
              </div>
            </div>
            <div className="col-6">
              <label className="form-label small" htmlFor="board-staff-daily-budget">
                Staff daily budget
              </label>
              <div className="input-group input-group-sm">
                <span className="input-group-text">US$</span>
                <input
                  id="board-staff-daily-budget"
                  type="number"
                  className="form-control"
                  min={0}
                  max={STAFF_DAILY_BUDGET_MAX_USD}
                  step={0.5}
                  value={draft.staff?.dailyBudgetUsd ?? BOARD_STAFF_DAILY_BUDGET_DEFAULT_USD}
                  aria-label="Staff daily budget in USD"
                  onChange={(ev) =>
                    setDraft((d) => ({
                      ...d,
                      staff: staffDraft(d, { dailyBudgetUsd: Number(ev.target.value) }),
                    }))
                  }
                />
                <span className="input-group-text">/ day</span>
              </div>
              <div className="form-text">
                Separate from the board chat and meeting cap. Exhausted staff budget re-queues work instead of failing it.
              </div>
            </div>
          </div>
          <div className="mb-2 mt-2">
            <label className="form-label small" htmlFor="board-review-digest">Digest email</label>
            <input
              id="board-review-digest"
              className="form-control form-control-sm"
              type="email"
              value={draft.review?.digestTo ?? ""}
              placeholder="founder@example.com"
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  review: {
                    digestTo: ev.target.value,
                    digestHourHkt: d.review?.digestHourHkt ?? 7,
                    sampleSize: d.review?.sampleSize ?? 8,
                  },
                }))
              }
            />
            <div className="form-text">One address. Sent from board@siutindei.com at 07:30 HKT when mail sending is on.</div>
          </div>

          <h3 className="h6 mt-4">DMARC</h3>
          <div className="form-check form-switch">
            <input
              className="form-check-input"
              type="checkbox"
              id="board-dmarc-enabled"
              checked={draft.dmarc?.enabled !== false}
              onChange={(ev) =>
                setDraft((d) => ({
                  ...d,
                  dmarc: dmarcDraft(d, { enabled: ev.target.checked }),
                }))
              }
            />
            <label className="form-check-label" htmlFor="board-dmarc-enabled">
              Record DMARC findings
            </label>
          </div>
          <div className="form-text">Parsing of aggregate mail stays on. This switch only stops findings and tasks.</div>
          <div className="mt-2">
            <label className="form-label small" htmlFor="board-dmarc-senders">Known sender domains</label>
            <input
              id="board-dmarc-senders"
              className="form-control form-control-sm"
              value={senderDomains}
              placeholder="google.com, icloud.com"
              onChange={(ev) => {
                const raw = ev.target.value;
                setSenderDomains(raw);
                const knownSenderDomains = raw
                  .split(",")
                  .map((part) => part.trim().toLowerCase())
                  .filter((part) => part.length > 0 && !part.includes(" ") && !part.includes("@"));
                setDraft((d) => ({ ...d, dmarc: dmarcDraft(d, { knownSenderDomains }) }));
              }}
            />
            <div className="form-text">
              amazonses.com, the mail domain and the outreach domain are always included. Add google.com or icloud.com
              when a config gap says mail from Gmail or iCloud failed DMARC.
            </div>
          </div>
          <div className="row g-2 mt-1">
            <div className="col-6">
              <label className="form-label small" htmlFor="board-dmarc-spoof">Spoof alert count</label>
              <input
                id="board-dmarc-spoof"
                type="number"
                min={1}
                max={100000}
                className="form-control form-control-sm"
                value={draft.dmarc?.spoofAlertCount ?? 20}
                onChange={(ev) =>
                  setDraft((d) => ({
                    ...d,
                    dmarc: dmarcDraft(d, { spoofAlertCount: Number(ev.target.value) }),
                  }))
                }
              />
            </div>
            <div className="col-6">
              <label className="form-label small" htmlFor="board-dmarc-silence">Silence days</label>
              <input
                id="board-dmarc-silence"
                type="number"
                min={1}
                max={30}
                className="form-control form-control-sm"
                value={draft.dmarc?.silenceDays ?? 3}
                onChange={(ev) =>
                  setDraft((d) => ({
                    ...d,
                    dmarc: dmarcDraft(d, { silenceDays: Number(ev.target.value) }),
                  }))
                }
              />
            </div>
          </div>
          <div className="form-text">
            An unknown source under 5 messages in 7 days stays informational. At this count on the newest report it is high.
          </div>
          <div className="row g-2 mt-1">
            <div className="col-4">
              <label className="form-label small" htmlFor="board-dmarc-policy-p">Expected policy</label>
              <select
                id="board-dmarc-policy-p"
                className="form-select form-select-sm"
                value={draft.dmarc?.expectedPolicy?.p || "quarantine"}
                onChange={(ev) =>
                  setDraft((d) => ({
                    ...d,
                    dmarc: dmarcDraft(d, { expectedPolicy: { p: ev.target.value } }),
                  }))
                }
              >
                <option value="none">none</option>
                <option value="quarantine">quarantine</option>
                <option value="reject">reject</option>
              </select>
            </div>
            <div className="col-4">
              <label className="form-label small" htmlFor="board-dmarc-policy-pct">Percent</label>
              <input
                id="board-dmarc-policy-pct"
                type="number"
                min={0}
                max={100}
                className="form-control form-control-sm"
                value={draft.dmarc?.expectedPolicy?.pct ?? 100}
                onChange={(ev) =>
                  setDraft((d) => ({
                    ...d,
                    dmarc: dmarcDraft(d, { expectedPolicy: { pct: Number(ev.target.value) } }),
                  }))
                }
              />
            </div>
            <div className="col-4">
              <label className="form-label small" htmlFor="board-dmarc-policy-sp">Subdomain</label>
              <select
                id="board-dmarc-policy-sp"
                className="form-select form-select-sm"
                value={draft.dmarc?.expectedPolicy?.sp ?? ""}
                onChange={(ev) =>
                  setDraft((d) => ({
                    ...d,
                    dmarc: dmarcDraft(d, { expectedPolicy: { sp: ev.target.value } }),
                  }))
                }
              >
                <option value="">same as policy</option>
                <option value="none">none</option>
                <option value="quarantine">quarantine</option>
                <option value="reject">reject</option>
              </select>
            </div>
          </div>
        </div>
      </div>
    </AdminEditorSection>
  );
}
