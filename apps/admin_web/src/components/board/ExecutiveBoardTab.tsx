import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { FinanceDataLoadOrError } from "../FinanceDataStatus";
import { BoardActionsList } from "./BoardActionsList";
import { BoardApprovalsList } from "./BoardApprovalsList";
import { BoardBoundariesCard } from "./BoardBoundariesCard";
import { BoardContentPlanCard } from "./BoardContentPlanCard";
import { BoardHoldsList } from "./BoardHoldsList";
import { BoardLessonsList } from "./BoardLessonsList";
import { BoardReviewSection } from "./BoardReviewSection";
import { BoardTodaySection } from "./BoardTodaySection";
import { BoardBriefEditor } from "./BoardBriefEditor";
import { BoardCharterEditor } from "./BoardCharterEditor";
import { BoardChatOffcanvas } from "./BoardChatOffcanvas";
import { BoardHeaderStrip } from "./BoardHeaderStrip";
import { BoardMailView } from "./BoardMailView";
import { BoardMessagesView } from "./BoardMessagesView";
import { BoardReceivablesView } from "./BoardReceivablesView";
import { BoardMeetingHistory } from "./BoardMeetingHistory";
import { BoardMeetingPanel } from "./BoardMeetingPanel";
import { BoardMemberEditor } from "./BoardMemberEditor";
import { BoardMembersStrip } from "./BoardMembersStrip";
import { BoardSettingsCard } from "./BoardSettingsCard";
import { BoardMarketSection } from "./BoardMarketSection";
import { BoardCalendarSection } from "./BoardCalendarSection";
import { BoardContentSection } from "./BoardContentSection";
import { BoardPipelineSection } from "./BoardPipelineSection";
import { BoardProgressSection } from "./BoardProgressSection";
import { BoardStaffSection } from "./BoardStaffSection";
import { BoardTasksSection } from "./BoardTasksSection";
import { BoardToolsCard } from "./BoardToolsCard";
import { BoardUpdatesComposer } from "./BoardUpdatesComposer";
import { StartMeetingForm } from "./StartMeetingForm";
import { useBoardStaff } from "../../hooks/useBoardStaff";
import { useBoard, useBoardUpdates } from "../../hooks/useBoard";
import { useBoardActions } from "../../hooks/useBoardActions";
import { useBoardCalendar } from "../../hooks/useBoardCalendar";
import { useBoardApprovals } from "../../hooks/useBoardApprovals";
import { useBoardBoundaries } from "../../hooks/useBoardBoundaries";
import { useBoardContentPlan } from "../../hooks/useBoardContentPlan";
import { useBoardHolds } from "../../hooks/useBoardHolds";
import { useBoardMessageStatus } from "../../hooks/useBoardMessages";
import { useBoardReview } from "../../hooks/useBoardReview";
import { createTaskMutationOptions } from "../../hooks/useBoardTasks";
import { useBoardToolCalls, useBoardTools } from "../../hooks/useBoardTools";
import {
  useBoardMeeting,
  useBoardMeetings,
  useCancelBoardMeeting,
  useStartBoardMeeting,
  type StartMeetingVariables,
} from "../../hooks/useBoardMeetings";
import { AdminTabList, type AdminTabItem } from "../ui";
import { getAdminApiErrorMessage } from "../../lib/apiAdminClient";
import { adminTabButtonId } from "../../lib/adminTabs";
import { isRowExpandedParam } from "../../lib/expandedRecord";
import {
  DEFAULT_BOARD_BOUNDARIES,
  effectiveToolLevel,
  readBoardTaskIdFromSearch,
  staffDraft,
  useBoardTaskParamWriter,
  type BoardMeetingMode,
  type BoardOverview,
} from "../../lib/boardModel";

type BoardSection = "today" | "review" | "calendar" | "progress" | "market" | "pipeline" | "content" | "actions" | "staff" | "tasks" | "approvals" | "mail" | "messages" | "receivables" | "meetings" | "members" | "brief" | "settings";

const CLOSED_MEETING = "__closed__";
const SECTION_ID_PREFIX = "board-section";
const SECTION_PANEL_ID = "board-section-panel";

const SECTIONS: readonly { readonly id: BoardSection; readonly label: string; readonly icon: string }[] = [
  { id: "today", label: "Today", icon: "bi-sunrise" },
  { id: "review", label: "Daily review", icon: "bi-sun" },
  { id: "calendar", label: "Calendar", icon: "bi-calendar-check" },
  { id: "progress", label: "Progress", icon: "bi-speedometer2" },
  { id: "market", label: "Market", icon: "bi-binoculars" },
  { id: "pipeline", label: "Pipeline", icon: "bi-funnel" },
  { id: "content", label: "Content", icon: "bi-calendar3" },
  { id: "actions", label: "Next actions", icon: "bi-list-check" },
  { id: "staff", label: "Staff", icon: "bi-people-fill" },
  { id: "tasks", label: "Tasks", icon: "bi-kanban" },
  { id: "approvals", label: "Approvals", icon: "bi-shield-check" },
  { id: "mail", label: "Mail", icon: "bi-envelope" },
  { id: "messages", label: "Messages", icon: "bi-chat-dots" },
  { id: "receivables", label: "Receivables", icon: "bi-receipt" },
  { id: "meetings", label: "Meetings", icon: "bi-people" },
  { id: "members", label: "Board members", icon: "bi-person-badge" },
  { id: "brief", label: "Charter & brief", icon: "bi-journal-richtext" },
  { id: "settings", label: "Settings", icon: "bi-gear" },
];

function errorText(err: unknown): string | null {
  if (!err) return null;
  return getAdminApiErrorMessage(err) ?? (err instanceof Error ? err.message : "Request failed.");
}

function sectionTabs(
  overview: BoardOverview | undefined,
  needsOwner: number,
  unreadMessages: number,
  calendarDue: { value: number; tone: "neutral" | "warning" },
): readonly AdminTabItem<BoardSection>[] {
  const counts: Partial<Record<BoardSection, { value: number; tone: "neutral" | "warning" }>> = {
    calendar: calendarDue,
    actions: { value: overview?.openActionCount ?? 0, tone: "neutral" },
    tasks: { value: needsOwner, tone: "warning" },
    approvals: { value: overview?.pendingApprovalCount ?? 0, tone: "warning" },
    mail: { value: overview?.unreadMailCount ?? 0, tone: "neutral" },
    messages: { value: unreadMessages, tone: "neutral" },
    receivables: { value: overview?.overdueInvoiceCount ?? 0, tone: "warning" },
  };
  return SECTIONS.map((s) => {
    const count = counts[s.id];
    return {
      id: s.id,
      label: s.label,
      icon: s.icon,
      ...(count && count.value > 0 ? { badge: count } : {}),
    };
  });
}

function sectionFromSearch(search: string, fallback: BoardSection): BoardSection {
  const params = new URLSearchParams(search.startsWith("?") ? search.slice(1) : search);
  const requested = params.get("section");
  if (requested && SECTIONS.some((s) => s.id === requested)) return requested as BoardSection;
  if (params.get("activity")) return "calendar";
  if (params.get("watch")) return "market";
  if (params.get("prospect")) return "pipeline";
  if (readBoardTaskIdFromSearch(search)) return "tasks";
  return fallback;
}

export function ExecutiveBoardTab() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const writeTaskParam = useBoardTaskParamWriter();
  const [chatPersonaId, setChatPersonaId] = useState<string | null>(null);
  const board = useBoard();
  const staff = useBoardStaff();
  const messageStatus = useBoardMessageStatus();
  const overviewEarly = board.overview;
  const section = sectionFromSearch(
    location.search,
    overviewEarly?.settings.staff?.enabled ? "today" : "actions",
  );
  const updatesQuery = useBoardUpdates(section === "brief");
  const actions = useBoardActions(section === "actions" || section === "members");
  const calendar = useBoardCalendar();
  const meetingsQuery = useBoardMeetings(section === "meetings");
  const startMeeting = useStartBoardMeeting();
  const cancelMeeting = useCancelBoardMeeting();
  const approvals = useBoardApprovals(section === "approvals");
  const holds = useBoardHolds(section === "approvals");
  const boundaries = useBoardBoundaries();
  const contentPlan = useBoardContentPlan();
  const tools = useBoardTools(section === "settings" || chatPersonaId !== null);
  const qc = useQueryClient();
  const handToStaff = useMutation(createTaskMutationOptions(qc));
  const lessons = useBoardReview(section === "settings");
  const [editPersonaId, setEditPersonaId] = useState<string | null>(null);
  // null = follow the running meeting (if any); CLOSED_MEETING = user closed the panel.
  const [selectedMeeting, setSelectedMeeting] = useState<string | null>(null);
  const [startForm, setStartForm] = useState<{ mode: BoardMeetingMode; topic: string } | null>(null);
  const [focusApprovalId, setFocusApprovalId] = useState<string | null>(null);
  const [focusThreadId, setFocusThreadId] = useState<string | null>(null);
  const [focusTaskId, setFocusTaskId] = useState<string | null>(() =>
    readBoardTaskIdFromSearch(window.location.search),
  );
  const [showCallLog, setShowCallLog] = useState(false);

  const overview = overviewEarly;
  const setSection = useCallback((id: BoardSection) => {
    const params = new URLSearchParams(location.search);
    params.set("section", id);
    const keep = id === "calendar" ? "activity" : id === "market" ? "watch" : id === "pipeline" ? "prospect" : null;
    for (const key of [...params.keys()]) {
      if (key !== keep && isRowExpandedParam(key)) params.delete(key);
    }
    navigate({ pathname: location.pathname, search: params.toString() }, { replace: true });
  }, [location.pathname, location.search, navigate]);
  useEffect(() => {
    const keep = section === "calendar" ? "activity" : section === "market" ? "watch" : section === "pipeline" ? "prospect" : null;
    const next = new URLSearchParams(searchParams);
    let changed = false;
    for (const key of [...next.keys()]) {
      if (key !== keep && isRowExpandedParam(key)) {
        next.delete(key);
        changed = true;
      }
    }
    if (changed) setSearchParams(next, { replace: true });
  }, [section, searchParams, setSearchParams]);
  const callLog = useBoardToolCalls(section === "settings" && showCallLog);
  const members = overview?.members ?? [];
  const toolsConfig = tools.data?.config ?? overview?.settings.tools;
  const runningId = overview?.runningMeeting?.meetingId ?? null;
  const selectedMeetingId =
    selectedMeeting === CLOSED_MEETING ? null : selectedMeeting ?? runningId;
  const meetingQuery = useBoardMeeting(section === "meetings" ? selectedMeetingId : null);

  const openActionsByPersona = useMemo(() => {
    const out: Record<string, number> = {};
    for (const a of actions.actions) {
      if (a.status === "open") out[a.persona] = (out[a.persona] ?? 0) + 1;
    }
    return out;
  }, [actions.actions]);

  const openMeeting = useCallback((meetingId: string) => {
    setSelectedMeeting(meetingId);
    setSection("meetings");
  }, [setSection]);

  const openStaffTask = useCallback((taskId: string) => {
    setFocusTaskId(taskId);
    writeTaskParam(taskId);
  }, [writeTaskParam]);

  const openApproval = useCallback((approvalId: string) => {
    setChatPersonaId(null);
    setFocusApprovalId(approvalId);
    setSection("approvals");
  }, [setSection]);

  const openMailThread = useCallback((threadId: string) => {
    setFocusThreadId(threadId);
    setSection("mail");
  }, [setSection]);

  const chatToolLabels = useMemo(() => {
    if (!chatPersonaId || !toolsConfig || !overview?.toolsEnabled) return [];
    const registry = tools.data?.registry ?? [];
    return registry
      .filter((t) => effectiveToolLevel(toolsConfig, t.id, chatPersonaId) !== "off")
      .map((t) => t.label);
  }, [chatPersonaId, toolsConfig, overview?.toolsEnabled, tools.data?.registry]);

  const runStandup = () => {
    startMeeting.mutate(
      { mode: "standup", chair: overview?.settings.defaultChair },
      { onSuccess: (m) => openMeeting(m.meetingId) },
    );
  };

  const startFromForm = (vars: StartMeetingVariables) => {
    startMeeting.mutate(vars, {
      onSuccess: (m) => {
        setStartForm(null);
        openMeeting(m.meetingId);
      },
    });
  };

  const planDeepDive = (topic = "") => {
    setStartForm({ mode: "deepDive", topic });
    setSection("meetings");
  };

  const chatMember = members.find((m) => m.id === chatPersonaId) ?? null;
  const editMember = members.find((m) => m.id === editPersonaId) ?? null;

  return (
    <div>
      <FinanceDataLoadOrError
        isLoading={board.isLoading}
        isError={board.isError}
        loadErrorMessage="Could not load the Executive Board. Check that the lxsoftware stack is deployed with the board routes."
        onRetry={() => void board.refetch()}
        isRetrying={board.isRefetching}
      />
      {!board.isLoading ? (
        <>
          {overview ? (
            <BoardHeaderStrip
              overview={overview}
              onRunStandup={runStandup}
              onPlanDeepDive={() => planDeepDive()}
              onOpenMeeting={openMeeting}
              isStarting={startMeeting.isPending}
              startError={errorText(startMeeting.error)}
            />
          ) : null}

          <AdminTabList
            tabs={sectionTabs(
              overview,
              staff.counts.needs_owner ?? 0,
              messageStatus.data?.unreadCount ?? 0,
              {
                value: (calendar.list.data?.counts.overdue ?? 0) + (calendar.list.data?.counts.today ?? 0),
                tone: (calendar.list.data?.counts.overdue ?? 0) > 0 ? "warning" : "neutral",
              },
            )}
            active={section}
            onChange={setSection}
            label="Board sections"
            idPrefix={SECTION_ID_PREFIX}
            panelId={SECTION_PANEL_ID}
            disabled={!overview}
          />

          {!overview ? (
            <p className="text-muted small mb-0">
              Board sections open once the overview loads. Retry to continue.
            </p>
          ) : null}

          <div
            id={SECTION_PANEL_ID}
            role="tabpanel"
            aria-labelledby={adminTabButtonId(SECTION_ID_PREFIX, section)}
          >
          {overview && section === "today" ? (
            <BoardTodaySection overview={overview} onOpenReview={() => setSection("review")} />
          ) : null}

          {overview && section === "review" ? <BoardReviewSection /> : null}

          {overview && section === "calendar" ? <BoardCalendarSection /> : null}

          {overview && section === "progress" ? (
            <BoardProgressSection
              onOpenSection={(id) => {
                const next = SECTIONS.find((s) => s.id === id);
                if (next) setSection(next.id);
              }}
            />
          ) : null}

          {overview && section === "market" ? <BoardMarketSection /> : null}

          {overview && section === "pipeline" ? <BoardPipelineSection /> : null}

          {overview && section === "content" ? <BoardContentSection /> : null}

          {overview && section === "actions" ? (
            <BoardActionsList
              actions={actions.actions}
              members={members}
              isLoading={actions.isLoading}
              onUpdate={(vars) => actions.update.mutate(vars)}
              onOpenMeeting={openMeeting}
              seats={staff.seats}
              isStaffEnabled={staff.enabled}
              isAssigning={handToStaff.isPending}
              assignErrorMessage={errorText(handToStaff.error)}
              onAssignToStaff={(body) => handToStaff.mutate(body)}
              onOpenStaffTask={openStaffTask}
            />
          ) : null}

          {overview && section === "staff" ? (
            <BoardStaffSection
              maxRunningTasks={overview.settings.staff?.maxRunningTasks}
              onOpenSettings={() => setSection("settings")}
              modelBySeat={overview.settings.staff?.modelBySeat}
              onSaveModel={(seatId, model) => {
                const current = overview.settings.staff?.modelBySeat ?? {};
                const next = { ...current };
                if (model) next[seatId] = model;
                else delete next[seatId];
                board.saveSettings.mutate({
                  staff: staffDraft(overview.settings, { modelBySeat: next }),
                });
              }}
            />
          ) : null}

          {overview && section === "tasks" ? (
            <BoardTasksSection focusTaskId={focusTaskId} onFocusConsumed={() => setFocusTaskId(null)} />
          ) : null}

          {overview && section === "approvals" ? (
            <>
              <BoardHoldsList
                holds={holds.holds}
                isLoading={holds.isLoading}
                isVetoing={holds.veto.isPending || holds.vetoClass.isPending}
                errorMessage={errorText(holds.error) ?? errorText(holds.veto.error) ?? errorText(holds.vetoClass.error)}
                onVeto={(holdId, reason) => holds.veto.mutate({ holdId, reason })}
                onVetoClass={(classKey) => holds.vetoClass.mutate(classKey)}
                onOpenMailThread={openMailThread}
              />
              <BoardApprovalsList
                approvals={approvals.approvals}
                members={members}
                isLoading={approvals.isLoading}
                isDeciding={approvals.decide.isPending}
                errorMessage={errorText(approvals.error) ?? errorText(approvals.decide.error)}
                onDecide={(vars) => approvals.decide.mutate(vars)}
                onOpenMeeting={openMeeting}
                onOpenMailThread={openMailThread}
                focusApprovalId={focusApprovalId}
              />
            </>
          ) : null}

          {overview && section === "mail" ? (
            <BoardMailView
              status={overview.mail}
              focusThreadId={focusThreadId}
              onFocusConsumed={() => setFocusThreadId(null)}
              errorText={errorText}
            />
          ) : null}

          {overview && section === "messages" ? <BoardMessagesView errorText={errorText} /> : null}

          {overview && section === "receivables" ? (
            <BoardReceivablesView overdueCount={overview.overdueInvoiceCount} errorText={errorText} />
          ) : null}

          {overview && section === "meetings" ? (
            <>
              {startForm ? (
                <StartMeetingForm
                  members={members}
                  defaultChair={overview.settings.defaultChair}
                  initialMode={startForm.mode}
                  initialTopic={startForm.topic}
                  isStarting={startMeeting.isPending}
                  onStart={startFromForm}
                  onCancel={() => setStartForm(null)}
                />
              ) : (
                <div className="d-flex gap-2 mb-3">
                  <button
                    type="button"
                    className="btn btn-outline-primary btn-sm"
                    disabled={Boolean(overview.runningMeeting)}
                    onClick={() => setStartForm({ mode: overview.settings.defaultMode, topic: "" })}
                  >
                    <i className="bi bi-plus-lg me-1" aria-hidden="true" />
                    New meeting…
                  </button>
                </div>
              )}
              {selectedMeetingId ? (
                <BoardMeetingPanel
                  data={meetingQuery.data}
                  isLoading={meetingQuery.isLoading}
                  members={members}
                  onCancel={(id) => cancelMeeting.mutate(id)}
                  isCancelling={cancelMeeting.isPending}
                  onClose={() => setSelectedMeeting(CLOSED_MEETING)}
                  onOpenApproval={openApproval}
                />
              ) : null}
              {cancelMeeting.error ? <div className="alert alert-danger py-2 small">{errorText(cancelMeeting.error)}</div> : null}
              <BoardMeetingHistory
                meetings={meetingsQuery.data ?? []}
                members={members}
                selectedMeetingId={selectedMeetingId}
                onOpen={openMeeting}
              />
            </>
          ) : null}

          {overview && section === "members" ? (
            <BoardMembersStrip
              members={members}
              chairId={overview.settings.defaultChair}
              openActionsByPersona={openActionsByPersona}
              onChat={setChatPersonaId}
              onEdit={setEditPersonaId}
            />
          ) : null}

          {overview && section === "brief" ? (
            <>
              <BoardCharterEditor
                key={`charter-${overview.charter.updatedAt ?? ""}`}
                charter={overview.charter}
                isSaving={board.saveCharter.isPending}
                errorMessage={errorText(board.saveCharter.error)}
                onSave={(c) => board.saveCharter.mutate(c)}
              />
              <BoardBriefEditor
                key={`brief-${overview.brief.updatedAt ?? ""}`}
                brief={overview.brief}
                isSaving={board.saveBrief.isPending}
                errorMessage={errorText(board.saveBrief.error)}
                onSave={(md) => board.saveBrief.mutate(md)}
              />
              <BoardUpdatesComposer
                updates={updatesQuery.data ?? []}
                isPosting={board.postUpdate.isPending}
                errorMessage={errorText(board.postUpdate.error)}
                onPost={(text) => board.postUpdate.mutate(text)}
              />
            </>
          ) : null}

          {overview && section === "settings" ? (
            <>
              {tools.data ? (
                <BoardToolsCard
                  key={`tools-${JSON.stringify(tools.data.config)}`}
                  payload={tools.data}
                  members={members}
                  isSaving={tools.save.isPending}
                  errorMessage={errorText(tools.save.error)}
                  onSave={(patch) => tools.save.mutate(patch)}
                  callLog={callLog.data}
                  isCallLogLoading={callLog.isLoading}
                  showCallLog={showCallLog}
                  onToggleCallLog={setShowCallLog}
                />
              ) : tools.isError ? (
                <div className="alert alert-danger py-2 small">{errorText(tools.error)}</div>
              ) : (
                <div className="card shadow-sm mb-4"><div className="card-body text-muted small">Loading tool permissions…</div></div>
              )}
              <BoardBoundariesCard
                key={`boundaries-${overview.settings.updatedAt ?? ""}`}
                boundaries={overview.settings.boundaries ?? DEFAULT_BOARD_BOUNDARIES}
                version={overview.settings.version}
                isSaving={boundaries.save.isPending}
                errorMessage={errorText(boundaries.save.error)}
                onSave={(next, version) => boundaries.save.mutate({ boundaries: next, version })}
              />
              <BoardContentPlanCard
                content={overview.settings.boundaries?.content}
                isSaving={contentPlan.save.isPending}
                errorMessage={errorText(contentPlan.save.error)}
                onSave={(plan) => {
                  const content = overview.settings.boundaries?.content;
                  if (content) contentPlan.save.mutate({ content, plan });
                }}
              />
              <BoardLessonsList
                lessons={lessons.lessons}
                isMutating={lessons.confirmLesson.isPending || lessons.dismissLesson.isPending}
                errorMessage={errorText(lessons.confirmLesson.error) ?? errorText(lessons.dismissLesson.error)}
                onConfirm={(id, instruction) => lessons.confirmLesson.mutate({ lessonId: id, instruction })}
                onDismiss={(id) => lessons.dismissLesson.mutate(id)}
              />
              <BoardSettingsCard
                key={`settings-${overview.settings.updatedAt ?? ""}`}
                overview={overview}
                members={members}
                isSaving={board.saveSettings.isPending}
                errorMessage={errorText(board.saveSettings.error)}
                onSave={(patch) => board.saveSettings.mutate(patch)}
                onRefreshRepo={() => board.refreshRepoSnapshot.mutate()}
                isRefreshingRepo={board.refreshRepoSnapshot.isPending}
                refreshRepoError={errorText(board.refreshRepoSnapshot.error)}
              />
            </>
          ) : null}
          </div>

          {overview ? (
            <BoardChatOffcanvas
              member={chatMember}
              isChair={chatMember?.id === overview.settings.defaultChair}
              toolLabels={chatToolLabels}
              onOpenApproval={openApproval}
              onClose={() => setChatPersonaId(null)}
              onStartMeeting={(mode, topic) => {
                setChatPersonaId(null);
                if (mode === "standup" && !topic) runStandup();
                else {
                  setStartForm({ mode, topic });
                  setSection("meetings");
                }
              }}
            />
          ) : null}

          {overview && editMember ? (
          <BoardMemberEditor
            key={`${editMember.id}-${editMember.updatedAt ?? ""}`}
            member={editMember}
            charter={overview.charter}
            isSaving={board.saveMember.isPending || board.resetMember.isPending}
            errorMessage={errorText(board.saveMember.error) ?? errorText(board.resetMember.error)}
            onSave={(personaId, override) =>
              board.saveMember.mutate({ personaId, override }, { onSuccess: () => setEditPersonaId(null) })
            }
            onReset={(personaId) => board.resetMember.mutate(personaId, { onSuccess: () => setEditPersonaId(null) })}
            onClose={() => setEditPersonaId(null)}
          />
          ) : null}
        </>
      ) : null}
    </div>
  );
}
