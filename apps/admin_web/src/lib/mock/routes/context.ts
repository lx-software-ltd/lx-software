/**
 * In-browser stand-in for the admin API, enabled with `VITE_ADMIN_MOCK=1`
 * (`npm run dev:mock`). Serves the fixtures in fixtures.ts, keeps PUT results
 * in memory for the session. Board settings are also written to sessionStorage so a
 * reload keeps the describe switch and the ignore list. The module signs the SPA in with a fake admin ID token so
 * every page renders with data and no AWS stack.
 *
 * Never enable in a production build: `isAdminMockEnabled()` is the only gate.
 */
import { messageApprovalsFixture } from "../messageApprovals";
import { socialApprovalsFixture, socialContentFixture } from "../socialApprovals";
import { contentSettingsFixture } from "../contentPlan";
import type {
  HouseFinanceData,
  FinancePersistedState,
} from "../../financeModel";
import type { FinanceHistoryItem } from "../../financeHistory";
import { financeHistoryFixture } from "../financeHistoryFixture";
import type {
  MirroredBookSummary,
} from "../../mirroredBook";
import {
  MIRRORED_STATEMENT_BOOK_KEYS,
  type StatementBookKey,
} from "../../financeTypes";
import {
  statementBookApiPath,
} from "../../statementOwners";
import {
  boardActionsFixture,
  boardApprovalsFixture,
  boardOverviewFixture,
  boardBreakersFixture,
  boardHoldsFixture,
  boardLessonsFixture,
  boardStaffFixture,
  boardTasksFixture,
  boardWatchesFixture,
  boardProspectsFixture,
  boardContentFixture,
  financeFixture,
  evolveSproutsBookFixture,
  evolveSproutsSummaryFixture,
  lxSoftwareBookFixture,
  siuTinDeiBookFixture,
} from "../fixtures";
import { FOUNDER_CALENDAR_SEED_PENDING, founderCalendarFixture } from "../founderCalendar";
import { findingAlphaBookFixture } from "../findingAlphaBook";
import {
  DEFAULT_LINKEDIN_SETTINGS,
  SAMPLE_LINKEDIN_IDEAS,
  SAMPLE_LINKEDIN_POSTS,
  type LinkedInAnalyticsConnection,
  type LinkedInConnection,
  type LinkedInIdea,
  type LinkedInPost,
  type LinkedInDraftSettings,
} from "../../linkedinModel";
import {
  DEFAULT_RESUME_SETTINGS,
  DOCX_TYPE,
  type JobApplication,
  type JobPosting,
  type ResumeDetail,
  type ResumeSettings,
} from "../../resumeModel";
import {
  DEFAULT_BOARD_BOUNDARIES,
  type BoardAction,
  type BoardApproval,
  type BoardBoundaries,
  type BoardBreaker,
  type BoardHold,
  type BoardLesson,
  type BoardSeat,
  type BoardTask,
  type BoardWatch,
  type BoardProspect,
  type BoardSequence,
  type BoardContentItem,
  type CalendarItem,
  type BoardCatalogJob,
  type BoardSettings,
  type BoardStagingPreview,
} from "../../boardModel";

export type StoredResume = ResumeDetail & { makeTemplate?: boolean; dataBase64?: string };

export type ResumeMockJob = {
  jobId: string;
  status: string;
  resumeIds: string[];
  error: string;
  findings: string[];
  runningAt: number;
  doneAt: number;
  settled: boolean;
  finish: () => void;
};

const RESUME_NOW = "2026-10-30T02:00:00Z";

function resumeParagraph(id: string, text: string, style: string, numbered = false) {
  return {
    id,
    text,
    style,
    numbered,
    inTable: false,
    inTextBox: false,
    runs: 1,
    chars: text.length,
  };
}

function sampleResume(): StoredResume {
  return {
    id: "res_alex",
    title: "Alex Example",
    kind: "template",
    format: "docx",
    source: "upload",
    file: { contentType: DOCX_TYPE, size: 12000 },
    extract: { status: "ready", error: "" },
    derivedFrom: null,
    createdAt: RESUME_NOW,
    updatedAt: RESUME_NOW,
    paragraphs: [
      resumeParagraph("p0", "Alex Example", "Title"),
      resumeParagraph("p1", "Engineer", "Heading1"),
      resumeParagraph("p2", "Builds billing exports.", "Normal"),
      resumeParagraph("p3", "Shipped the monthly export.", "ListBullet", true),
    ],
    layout: {
      paragraphs: [
        { id: "p0", role: "name" },
        { id: "p1", role: "headline" },
        { id: "p2", role: "summary" },
        { id: "p3", role: "bullet" },
      ],
      roles: [{ headerId: "p1", bulletIds: ["p3"] }],
      overrides: {},
    },
    generation: null,
  };
}

type MockState = {
  finance: FinancePersistedState;
  financeHistory: FinanceHistoryItem[];
  books: Record<string, HouseFinanceData>;
  mirrorSummaries: Partial<Record<StatementBookKey, MirroredBookSummary>>;
  seats: BoardSeat[];
  tasks: BoardTask[];
  actions: BoardAction[];
  holds: BoardHold[];
  boundaries: BoardBoundaries;
  lessons: BoardLesson[];
  breakers: BoardBreaker[];
  watches: BoardWatch[];
  prospects: BoardProspect[];
  sequences: Record<string, BoardSequence>;
  content: BoardContentItem[];
  calendar: CalendarItem[];
  calendarSeedPending: number;
  approvals: BoardApproval[];
  settings: BoardSettings;
  staging: BoardStagingPreview;
  catalogJobs: Record<string, BoardCatalogJob>;
  linkedin: {
    settings: LinkedInDraftSettings;
    posts: LinkedInPost[];
    ideas: LinkedInIdea[];
    connection: LinkedInConnection;
    analytics: LinkedInAnalyticsConnection;
    oauthState: string;
    character: {
      photo: { contentType: string; dataBase64: string } | null;
      sheet: { contentType: string; dataBase64: string } | null;
      candidates: { id: string; contentType: string; dataBase64: string }[];
    };
    images: Record<string, { contentType: string; dataBase64: string }>;
  };
  resume: {
    enabled: boolean;
    settings: ResumeSettings;
    templateResumeId: string;
    defaultModel: string;
    spendUsdMonth: number;
    pdfCjk: boolean;
    resumes: StoredResume[];
    postings: JobPosting[];
    applications: JobApplication[];
    jobs: ResumeMockJob[];
    seq: number;
  };
};

function initialMockState(): MockState {
  return {
    finance: structuredClone(financeFixture) as FinancePersistedState,
    financeHistory: structuredClone(financeHistoryFixture) as FinanceHistoryItem[],
    books: {
      siutindei: structuredClone(siuTinDeiBookFixture) as HouseFinanceData,
      findingalpha: structuredClone(findingAlphaBookFixture) as HouseFinanceData,
      "lx-software": structuredClone(lxSoftwareBookFixture) as HouseFinanceData,
      evolvesprouts: structuredClone(evolveSproutsBookFixture) as HouseFinanceData,
    },
    mirrorSummaries: {
      evolveSprouts: {
        ...structuredClone(evolveSproutsSummaryFixture),
        skippedIncomplete: 3,
        skippedIncompleteRows: [
          {
            kind: "invoice",
            id: "inv-undated",
            label: "INV-1 Example Family",
            missing: ["currency", "date"],
            countedTwice: true,
          },
          {
            kind: "expense",
            id: "exp-blank",
            label: "Example Vendor INV-9",
            missing: ["amount"],
          },
          {
            kind: "refund",
            id: "ref-open",
            label: "ref-open",
            missing: ["date"],
          },
        ],
      },
    },
    seats: structuredClone(boardStaffFixture.seats) as BoardSeat[],
    tasks: structuredClone(boardTasksFixture),
    actions: structuredClone(boardActionsFixture) as BoardAction[],
    holds: structuredClone(boardHoldsFixture) as BoardHold[],
    boundaries: { ...structuredClone(DEFAULT_BOARD_BOUNDARIES), content: structuredClone(contentSettingsFixture) },
    lessons: structuredClone(boardLessonsFixture) as BoardLesson[],
    breakers: structuredClone(boardBreakersFixture) as BoardBreaker[],
    watches: structuredClone(boardWatchesFixture) as BoardWatch[],
    prospects: structuredClone(boardProspectsFixture) as BoardProspect[],
    sequences: {},
    content: structuredClone([...boardContentFixture, ...socialContentFixture]) as BoardContentItem[],
    calendar: founderCalendarFixture(),
    calendarSeedPending: FOUNDER_CALENDAR_SEED_PENDING,
    approvals: structuredClone([...socialApprovalsFixture, ...boardApprovalsFixture, ...messageApprovalsFixture]) as BoardApproval[],
    settings: structuredClone(boardOverviewFixture.settings) as BoardSettings,
    staging: {
      status: "diverged",
      behindBy: 3,
      aheadBy: 1,
      canPromote: false,
      commits: [{ sha: "a1b2c3d4", message: "board: #42 add booking" }],
    },
    catalogJobs: {},
    linkedin: {
      settings: structuredClone(DEFAULT_LINKEDIN_SETTINGS),
      posts: structuredClone(SAMPLE_LINKEDIN_POSTS),
      ideas: structuredClone(SAMPLE_LINKEDIN_IDEAS),
      connection: {
        status: "not_connected",
        channel: "profile",
        memberName: "",
        organizationId: "",
        organizationName: "",
        organizations: [],
        tokenExpiresAt: "",
        includeOrganizations: false,
        includeMemberAnalytics: false,
        appConfigured: true,
        appStatus: "ready",
      },
      analytics: {
        status: "not_connected",
        memberName: "",
        tokenExpiresAt: "",
        appConfigured: true,
        appStatus: "ready",
      },
      oauthState: "",
      character: { photo: null, sheet: null, candidates: [] },
      images: {},
    },
    resume: {
      enabled: true,
      settings: structuredClone(DEFAULT_RESUME_SETTINGS),
      templateResumeId: "res_alex",
      defaultModel: "mistralai/mistral-large-4-0",
      spendUsdMonth: 0.02,
      pdfCjk: false,
      resumes: [sampleResume()],
      postings: [
        {
          id: "post_northwind",
          title: "Engineer",
          company: "Northwind",
          url: "",
          location: "",
          adText: "Northwind needs an engineer who already built a billing export.",
          createdAt: RESUME_NOW,
        },
      ],
      applications: [
        {
          id: "app_northwind",
          resumeId: "res_alex",
          postingId: "post_northwind",
          company: "Northwind",
          position: "Engineer",
          recruiter: {
            name: "Morgan Example",
            email: "morgan.example@example.com",
            phone: "+1-555-0100",
          },
          status: "saved",
          appliedAt: "",
          nextStepAt: "",
          notes: "",
          createdAt: RESUME_NOW,
          updatedAt: RESUME_NOW,
        },
      ],
      jobs: [],
      seq: 1,
    },
  };
}

const BOARD_SETTINGS_SNAPSHOT = "lx-mock-board-settings";

type BoardSettingsSnapshot = {
  settings?: BoardSettings;
  boundaries?: BoardBoundaries;
};

function liveSession(): Storage | null {
  if (import.meta.env.MODE === "test") return null;
  if (typeof sessionStorage === "undefined") return null;
  return sessionStorage;
}

function readSnapshot(storage: Pick<Storage, "getItem" | "removeItem">): BoardSettingsSnapshot | null {
  const text = storage.getItem(BOARD_SETTINGS_SNAPSHOT);
  if (!text) return null;
  try {
    const parsed = JSON.parse(text) as BoardSettingsSnapshot;
    if (!parsed || typeof parsed !== "object") return null;
    return parsed;
  } catch {
    storage.removeItem(BOARD_SETTINGS_SNAPSHOT);
    return null;
  }
}

function applySnapshot(target: MockState, parsed: BoardSettingsSnapshot): void {
  if (parsed.settings && typeof parsed.settings === "object") {
    target.settings = { ...target.settings, ...parsed.settings };
  }
  if (parsed.boundaries && typeof parsed.boundaries === "object") {
    target.boundaries = { ...target.boundaries, ...parsed.boundaries };
  }
}

/** Remember the board settings currently in the mock, so a reload can restore them. */
export function captureBoardSettings(storage: Pick<Storage, "setItem">): void {
  const body: BoardSettingsSnapshot = { settings: state.settings, boundaries: state.boundaries };
  storage.setItem(BOARD_SETTINGS_SNAPSHOT, JSON.stringify(body));
}

/** Put a previously captured board settings snapshot back onto the mock. */
export function restoreBoardSettings(storage: Pick<Storage, "getItem" | "removeItem">): void {
  const parsed = readSnapshot(storage);
  if (parsed) applySnapshot(state, parsed);
}

function rememberIfLive(): void {
  const storage = liveSession();
  if (storage) captureBoardSettings(storage);
}

function watchBoardSettings(raw: MockState): MockState {
  return new Proxy(raw, {
    set(target, prop, value) {
      Reflect.set(target, prop, value);
      if (prop === "settings" || prop === "boundaries") rememberIfLive();
      return true;
    },
  });
}

function bootState(): MockState {
  const raw = initialMockState();
  const storage = liveSession();
  if (storage) {
    const parsed = readSnapshot(storage);
    if (parsed) applySnapshot(raw, parsed);
  }
  return watchBoardSettings(raw);
}

export let state: MockState = bootState();

export function resetAdminMockState(): void {
  const storage = liveSession();
  if (storage) storage.removeItem(BOARD_SETTINGS_SNAPSHOT);
  state = watchBoardSettings(initialMockState());
}

export function setMockStaging(preview: BoardStagingPreview): void {
  state.staging = { ...preview };
}

export function mirroredBookFromPath(
  pathname: string,
): { key: StatementBookKey; rest: string } | null {
  const prefix = "/v1/admin/";
  const restPath = pathname.startsWith(prefix) ? pathname.slice(prefix.length) : pathname.replace(/^\//, "");
  const [slug, ...tail] = restPath.split("/").filter(Boolean);
  if (!slug) return null;
  const key = MIRRORED_STATEMENT_BOOK_KEYS.find((book) => statementBookApiPath(book).endsWith(`/${slug}`));
  if (!key) return null;
  return { key, rest: tail.join("/") };
}

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function notFound(path: string): Response {
  return json({ message: `Mock API has no route for ${path}` }, 404);
}

export function parseBody(init: RequestInit): Record<string, unknown> {
  if (typeof init.body !== "string" || !init.body) return {};
  try {
    return JSON.parse(init.body) as Record<string, unknown>;
  } catch {
    return {};
  }
}

export const FINANCE_LIST_KEYS: Readonly<Record<string, keyof FinancePersistedState>> = {
  investments: "investmentRecords",
  savings: "savingsRecords",
  pension: "pensionRecords",
  accounts: "accountRecords",
  liabilities: "liabilityRecords",
  allocations: "allocationRecords",
  income: "incomeRecords",
  expenses: "expenseRecords",
};

export function fxRates(url: URL): Response {
  const base = url.searchParams.get("base") ?? "HKD";
  const quotes = (url.searchParams.get("quotes") ?? "").split(",").filter(Boolean);
  // HKD per 1 unit of each currency. Frankfurter rows mean 1 base = rate quote.
  const inHkd: Record<string, number> = { HKD: 1, USD: 7.8, GBP: 9.9, EUR: 8.5, CNY: 1.08, SGD: 5.8, AED: 2.12 };
  const baseHkd = inHkd[base] ?? 1;
  const date = new Date().toISOString().slice(0, 10);
  return json(
    quotes.map((quote) => ({
      date,
      base,
      quote,
      rate: baseHkd / (inHkd[quote] ?? 1),
    })),
  );
}

export function overlayUsageRange<T extends { from: string; to: string }>(
  url: URL,
  fixture: T,
): T {
  const from = url.searchParams.get("from");
  const to = url.searchParams.get("to");
  if (!from && !to) return fixture;
  return { ...fixture, from: from || fixture.from, to: to || fixture.to };
}

export function quotes(url: URL): Response {
  const symbols = (url.searchParams.get("symbols") ?? "").split(",").filter(Boolean);
  const prices: Record<string, { price: number; currency: string }> = {
    "US:VOO": { price: 512.4, currency: "USD" },
    BTC: { price: 71_250, currency: "USD" },
  };
  return json(
    symbols.map((symbol) => {
      const hit = prices[decodeURIComponent(symbol)];
      return hit
        ? { symbol, yahooSymbol: symbol, price: hit.price, currency: hit.currency }
        : { symbol, yahooSymbol: symbol, error: "No mock quote" };
    }),
  );
}


export function countsFromTasks(tasks: readonly BoardTask[]): Record<string, number> {
  const counts: Record<string, number> = {
    queued: 0,
    running: 0,
    waiting_approval: 0,
    waiting_subtask: 0,
    review: 0,
    returned: 0,
    delivered: 0,
    needs_owner: 0,
    failed: 0,
    cancelled: 0,
  };
  for (const task of tasks) counts[task.status] = (counts[task.status] ?? 0) + 1;
  return counts;
}
