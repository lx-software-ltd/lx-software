/**
 * Deterministic fixture data for `VITE_ADMIN_MOCK=1` (see mockAdminApi.ts).
 * Values are invented; they exist so every table, badge and total row renders
 * with realistic density for layout work, screenshots and Playwright checks.
 */
import type { AdminAssetMeta } from "../../hooks/useAdminAssets";
import type { BankSyncState } from "../bankSyncModel";
import {
  BOARD_CODE_CI_FIX_MAX_ROUNDS,
  BOARD_PERSONA_DEFAULTS,
  BOARD_STAFF_SEAT_DEFAULTS,
  BOARD_TOOL_DEFINITIONS,
} from "../contracts/generated";
import type {
  BoardAction,
  BoardApproval,
  BoardMeetingSummary,
  BoardOverview,
  BoardReceivablesPayload,
  BoardSeat,
  BoardBreaker,
  BoardHold,
  BoardLesson,
  BoardProgressSnapshot,
  BoardReviewSnapshot,
  BoardStaffPayload,
  BoardTask,
  BoardTaskDetailPayload,
  BoardToolsConfig,
  BoardToolsPayload,
  BoardWatch,
  BoardChangeNote,
  BoardOutreachStats,
  BoardSequence,
  BoardContentItem,
  BoardMailThread,
} from "../boardModel";
import { DEFAULT_BOARD_BOUNDARIES } from "../boardModel";
import type { OpenRouterUsagePayload } from "../openrouterUsage";
import { boardReviewSampleFixture } from "./boardReviewSampleFixture";
import type { AwsBillingPayload } from "../awsBilling";
import type { FinancePersistedState, HouseFinanceData } from "../financeModel";
import type { MirroredBookSummary } from "../mirroredBook";

const TODAY = new Date();
const isoDaysAgo = (days: number): string =>
  new Date(TODAY.getTime() - days * 86_400_000).toISOString();
const dateDaysAgo = (days: number): string => isoDaysAgo(days).slice(0, 10);

const hillmarton: HouseFinanceData = {
  defaultCurrency: "GBP",
  float: { amount: 1250, currency: "GBP" },
  lines: [
    {
      id: "hl-1",
      dateUtc: isoDaysAgo(3),
      type: "income",
      description: "Rent — September",
      netAmount: 2100,
      vat: 0,
      currency: "GBP",
      grossAmount: 2100,
    },
    {
      id: "hl-2",
      dateUtc: isoDaysAgo(9),
      type: "expenditure",
      description: "Boiler service and gas safety certificate (annual)",
      netAmount: 145,
      vat: 29,
      currency: "GBP",
      grossAmount: 174,
      sourceAssetKeys: ["uploads/hillmarton/2026-08-boiler-service.pdf"],
    },
    {
      id: "hl-3",
      dateUtc: isoDaysAgo(31),
      type: "mortgage",
      description: "Mortgage instalment",
      netAmount: 1380.42,
      vat: 0,
      currency: "GBP",
      grossAmount: 1380.42,
    },
  ],
};

const morrison: HouseFinanceData = {
  defaultCurrency: "HKD",
  float: { amount: 8000, currency: "HKD" },
  lines: [
    {
      id: "mo-1",
      dateUtc: isoDaysAgo(5),
      type: "expenditure",
      description: "Management fee",
      netAmount: 2650,
      vat: 0,
      currency: "HKD",
      grossAmount: 2650,
    },
  ],
};

export const financeFixture: FinancePersistedState = {
  hillmarton,
  morrison,
  incomeRecords: [
    { id: "in-1", category: "Salary", description: "LX Software salary", amount: 62000, currency: "HKD", amountPeriod: "month" },
    { id: "in-2", category: "Rent", description: "Hillmarton rent", amount: 2100, currency: "GBP", amountPeriod: "month", relatedHouse: "hillmarton" },
  ],
  expenseRecords: [
    { id: "ex-1", category: "Mortgage", description: "Hillmarton mortgage", amount: 1380.42, currency: "GBP", amountPeriod: "month", relatedHouse: "hillmarton" },
    { id: "ex-2", category: "Utility", description: "Electricity and gas (CLP + Towngas)", amount: 1450, currency: "HKD", amountPeriod: "month", relatedHouse: "morrison" },
    { id: "ex-3", category: "Insurance", description: "Family health cover", amount: 28800, currency: "HKD", amountPeriod: "year" },
    { id: "ex-4", category: "Education", description: "School fees", amount: 165000, currency: "HKD", amountPeriod: "year", isAllocate: true },
    { id: "ex-5", category: "Helper", description: "Domestic helper salary and levy", amount: 5200, currency: "HKD", amountPeriod: "month" },
  ],
  expenseIncomeAllocationPercents: { taxOnIncomePercent: 15, investmentOnIncomePercent: 10, savingOnIncomePercent: 5 },
  investmentRecords: [
    { id: "iv-1", category: "Real Estate", currency: "GBP", assetType: "Fixed", provider: "Hillmarton Road", principalAmount: 415000, relatedHouse: "hillmarton", currentValue: 512000, lastUpdated: dateDaysAgo(120) },
    { id: "iv-2", category: "ETF", currency: "USD", assetType: "Liquid", provider: "Interactive Brokers", principalAmount: 42000, unit: 310, ticker: "US:VOO", lastUpdated: dateDaysAgo(2) },
    { id: "iv-3", category: "Crypto", currency: "USD", assetType: "Liquid", provider: "Coinbase", principalAmount: 61000, unit: 0.85, cryptoCurrency: "BTC", lastUpdated: dateDaysAgo(2) },
    { id: "iv-4", category: "Fixed Term Deposit", currency: "HKD", assetType: "Fixed", provider: "HSBC 12-month", principalAmount: 300000, lastUpdated: dateDaysAgo(45) },
  ],
  savingsRecords: [
    { id: "sv-1", deposit: "Emergency fund", assetType: "Liquid", description: "Instant access", value: 180000, currency: "HKD" },
    { id: "sv-2", deposit: "Premium Bonds", assetType: "Liquid", description: "NS&I", value: 25000, currency: "GBP" },
  ],
  pensionRecords: [
    { id: "pn-1", fund: "MPF — Manulife", description: "Employer + employee contributions", value: 486000, currency: "HKD", lastUpdated: dateDaysAgo(20) },
    { id: "pn-2", fund: "UK SIPP", description: "Vanguard LifeStrategy 80", value: 91000, currency: "GBP", lastUpdated: dateDaysAgo(200) },
  ],
  accountRecords: [
    { id: "ac-1", description: "HSBC HK current", accountType: "Bank Account", billingCycleDay: 1, recordedValue: 128430.5, currency: "HKD", lastUpdated: dateDaysAgo(1) },
    { id: "ac-2", description: "Monzo", accountType: "Bank Account", billingCycleDay: 1, recordedValue: 3120.12, currency: "GBP", lastUpdated: dateDaysAgo(1) },
    { id: "ac-3", description: "Amex Platinum", accountType: "Credit Card", billingCycleDay: 14, recordedValue: 18250, lastStatementAmount: 16400, currency: "HKD", lastUpdated: dateDaysAgo(95) },
    { id: "ac-4", description: "Revolut", accountType: "Debit Card", billingCycleDay: 28, recordedValue: 640, currency: "EUR", lastUpdated: dateDaysAgo(4) },
  ],
  liabilityRecords: [
    { id: "li-1", description: "Hillmarton mortgage (Nationwide)", liabilityType: "Mortgage", outstandingBalance: 284000, currency: "GBP", interestRatePercent: 4.15, relatedHouse: "hillmarton", lastUpdated: dateDaysAgo(130) },
    { id: "li-2", description: "Car loan", liabilityType: "Loan", outstandingBalance: 96000, currency: "HKD", interestRatePercent: 2.9, lastUpdated: dateDaysAgo(10) },
  ],
  allocationRecords: [
    { expenseId: "ex-4", description: "School fees", monthlyAmount: 13750, accumulatedAmount: 41250, currency: "HKD", lastUpdated: dateDaysAgo(6) },
    { expenseId: "custom-1", description: "Japan trip", monthlyAmount: 0, accumulatedAmount: 22000, currency: "HKD", isCustomAllocation: true, lastUpdated: dateDaysAgo(30) },
    { expenseId: "custom-2", description: "Retirement top-up", monthlyAmount: 0, accumulatedAmount: 15000, currency: "HKD", isCustomAllocation: true, isPension: true, lastUpdated: dateDaysAgo(30) },
  ],
};

export const siuTinDeiBookFixture: HouseFinanceData = {
  defaultCurrency: "HKD",
  float: { amount: 0, currency: "HKD" },
  lines: [
    { id: "std-1", dateUtc: isoDaysAgo(2), type: "income", description: "Listing plan — Little Explorers", netAmount: 1200, vat: 0, currency: "HKD", grossAmount: 1200 },
    { id: "std-2", dateUtc: isoDaysAgo(6), type: "expenditure", description: "AWS — August", netAmount: 312.4, vat: 0, currency: "USD", grossAmount: 312.4, sourceAssetKeys: ["uploads/siutindei/aws-2026-08.pdf"] },
    { id: "std-3", dateUtc: isoDaysAgo(12), type: "expenditure", description: "Apple Developer Program", netAmount: 99, vat: 0, currency: "USD", grossAmount: 99 },
  ],
};

export const lxSoftwareBookFixture: HouseFinanceData = {
  defaultCurrency: "HKD",
  float: { amount: 0, currency: "HKD" },
  lines: [
    { id: "lx-1", dateUtc: isoDaysAgo(1), type: "income", description: "Consulting — invoice 2026-031", netAmount: 48000, vat: 0, currency: "HKD", grossAmount: 48000 },
    { id: "lx-2", dateUtc: isoDaysAgo(15), type: "expenditure", description: "Company secretary annual fee", netAmount: 3800, vat: 0, currency: "HKD", grossAmount: 3800 },
  ],
};

export const evolveSproutsBookFixture: HouseFinanceData = {
  defaultCurrency: "HKD",
  float: { amount: 0, currency: "HKD" },
  lines: [
    { id: "es-inv-1", dateUtc: isoDaysAgo(3), type: "income", description: "INV-42 Alpha School", netAmount: 860, vat: 0, currency: "HKD", grossAmount: 860 },
    { id: "es-exp-1", dateUtc: isoDaysAgo(4), type: "expenditure", description: "Example Vendor INV-9", netAmount: 240, vat: 0, currency: "HKD", grossAmount: 240 },
    { id: "es-ref-1", dateUtc: isoDaysAgo(8), type: "expenditure", description: "[evolve-sprouts] Refund ref-1", netAmount: 40, vat: 0, currency: "HKD", grossAmount: 40 },
  ],
};

export const evolveSproutsSummaryFixture: MirroredBookSummary = {
  configured: true,
  syncedAt: isoDaysAgo(0),
  lastAttemptAt: isoDaysAgo(0),
  pendingSince: null,
  syncError: null,
  outstandingByCurrency: { HKD: 1280, USD: 45 },
  openInvoices: 3,
  submittedExpenses: 2,
  paidExpenses: 4,
  skippedUnsupportedCurrency: 0,
  skippedIncomplete: 0,
};

export const assetsFixture: readonly AdminAssetMeta[] = [
  { pk: "ASSET#uploads/hillmarton/2026-08-boiler-service.pdf", sk: "META", size: 182_331, uploadedAt: isoDaysAgo(9), fileName: "2026-08-boiler-service.pdf", house: "hillmarton" },
  { pk: "ASSET#uploads/siutindei/aws-2026-08.pdf", sk: "META", size: 96_004, uploadedAt: isoDaysAgo(6), fileName: "aws-2026-08.pdf", house: "siutindei" },
  { pk: "ASSET#uploads/morrison/management-fee-notice.jpg", sk: "META", size: 1_204_112, uploadedAt: isoDaysAgo(40), fileName: "management-fee-notice.jpg", house: "morrison" },
  {
    pk: "ASSET#inbound/hillmarton/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/00_KDQ170167_-_Landlord_Statement.pdf",
    sk: "META",
    size: 244_357,
    uploadedAt: isoDaysAgo(0),
    fileName: "KDQ170167_-_Landlord_Statement.pdf",
    house: "hillmarton",
  },
];

export const bankingFixture: BankSyncState = {
  enabled: true,
  callbackPath: "/v1/admin/banking/callback",
  sessions: [
    {
      sessionId: "sess-monzo",
      bankName: "Monzo",
      bankCountry: "GB",
      validUntil: isoDaysAgo(-9),
      createdAt: isoDaysAgo(81),
      accounts: [{ uid: "acct-monzo-1", name: "Monzo current", identifier: "04-00-04 ••••1234", currency: "GBP" }],
    },
    {
      sessionId: "sess-revolut",
      bankName: "Revolut",
      bankCountry: "IE",
      validUntil: isoDaysAgo(-150),
      createdAt: isoDaysAgo(30),
      accounts: [
        { uid: "acct-rev-eur", product: "Personal", identifier: "IE•••• 7781", currency: "EUR" },
        { uid: "acct-rev-gbp", product: "Personal", identifier: "GB•••• 0091", currency: "GBP" },
      ],
    },
  ],
  mappings: [
    { accountUid: "acct-monzo-1", accountRecordId: "ac-2" },
    { accountUid: "acct-rev-eur", accountRecordId: "ac-4" },
  ],
  lastSync: {
    at: isoDaysAgo(0),
    results: [
      { accountUid: "acct-monzo-1", accountRecordId: "ac-2", status: "ok", balance: 3120.12, currency: "GBP", balanceType: "interimAvailable" },
      { accountUid: "acct-rev-eur", accountRecordId: "ac-4", status: "error", message: "Consent requires re-authentication" },
    ],
  },
};

const toolsConfig: BoardToolsConfig = {
  enabled: true,
  globalMode: "propose",
  matrix: Object.fromEntries(
    BOARD_TOOL_DEFINITIONS.map((tool) => [
      tool.id,
      Object.fromEntries(BOARD_PERSONA_DEFAULTS.map((p, i) => [p.id, i % 3 === 0 ? "propose" : "read"])),
    ]),
  ),
  allowList: ["owner@example.com", "@siutindei.com"],
  spendCaps: { metaAdsDailyUsd: 10, metaAdsMonthlyUsd: 50 },
};

export const boardMeetingsFixture: readonly BoardMeetingSummary[] = [
  {
    meetingId: "mtg-3",
    status: "succeeded",
    mode: "standup",
    chair: "ceo",
    topic: "",
    trigger: "schedule:morning",
    phase: "done",
    phases: ["agenda", "round", "minutes"],
    createdAt: isoDaysAgo(0),
    updatedAt: isoDaysAgo(0),
    headline: "Ship the provider onboarding form before chasing more listings",
    actionCount: 4,
    usage: { promptTokens: 18200, completionTokens: 3900, totalTokens: 22100, cost: 0.41 },
  },
  {
    meetingId: "mtg-2",
    status: "failed",
    mode: "deepDive",
    chair: "cto",
    topic: "Search relevance and ranking for activity listings",
    trigger: "manual",
    phase: "round",
    phases: ["agenda", "round", "minutes"],
    createdAt: isoDaysAgo(2),
    updatedAt: isoDaysAgo(2),
    headline: "",
    actionCount: 0,
    usage: { promptTokens: 6000, completionTokens: 800, totalTokens: 6800, cost: 0.12 },
    errorMessage: "Daily budget exhausted",
  },
  {
    meetingId: "mtg-1",
    status: "succeeded",
    mode: "standup",
    chair: "ceo",
    topic: "",
    trigger: "schedule:evening",
    phase: "done",
    phases: ["agenda", "round", "minutes"],
    createdAt: isoDaysAgo(1),
    updatedAt: isoDaysAgo(1),
    headline: "Pricing page copy and FPS reference on invoices",
    actionCount: 2,
    usage: { promptTokens: 15100, completionTokens: 3100, totalTokens: 18200, cost: 0.34 },
  },
];

export const boardActionsFixture: readonly BoardAction[] = [
  {
    actionId: "act-1",
    title: "Publish provider onboarding form",
    detail: "Replace the Google Form with the in-app flow so listings get structured data from day one.",
    persona: "cpo",
    priority: "now",
    effort: "M",
    metric: "providers onboarded / week",
    dependsOn: [],
    status: "open",
    note: "",
    meetingId: "mtg-3",
    reaffirmedByMeetingIds: ["mtg-1"],
    dueAt: isoDaysAgo(-5),
    createdAt: isoDaysAgo(1),
    updatedAt: isoDaysAgo(0),
  },
  {
    actionId: "act-2",
    title: "Add FPS reference to invoice PDF",
    detail: "Payments arrive without a reference; matching is manual.",
    persona: "cfo",
    priority: "next",
    effort: "S",
    metric: "unmatched payments",
    dependsOn: [],
    status: "open",
    note: "",
    meetingId: "mtg-1",
    reaffirmedByMeetingIds: [],
    dueAt: null,
    createdAt: isoDaysAgo(1),
    updatedAt: isoDaysAgo(1),
  },
  {
    actionId: "act-3",
    title: "Instagram launch teaser",
    detail: "Three posts announcing the September provider cohort.",
    persona: "cmo",
    priority: "later",
    effort: "S",
    metric: "profile visits",
    dependsOn: ["act-1"],
    status: "done",
    note: "Posted 2 Sep.",
    meetingId: "mtg-1",
    reaffirmedByMeetingIds: [],
    dueAt: null,
    createdAt: isoDaysAgo(3),
    updatedAt: isoDaysAgo(0),
  },
];

export const boardApprovalsFixture: readonly BoardApproval[] = [
  {
    approvalId: "apr-1",
    status: "pending",
    personaId: "cmo",
    displayName: "CMO",
    toolId: "mail",
    toolLabel: "Mail",
    op: "mail_send",
    kind: "write",
    arguments: {
      to: ["contact#3"],
      subject: "Your Siu Tin Dei listing is live",
      body: "Hi there,\n\nYour listing is now visible to parents. Reply to this email if anything looks wrong.\n\nSiu Tin Dei",
    },
    summary: "Send launch confirmation to a newly onboarded provider",
    reason: "Recipient is outside the allow-list",
    context: { kind: "meeting", meetingId: "mtg-3", phase: "round" },
    createdAt: isoDaysAgo(0),
    updatedAt: isoDaysAgo(0),
  },
];

export const boardToolsFixture: BoardToolsPayload = {
  config: toolsConfig,
  effective: toolsConfig.matrix,
  enabled: true,
  envDisabled: false,
  registry: BOARD_TOOL_DEFINITIONS.map((tool) => ({
    id: tool.id,
    label: tool.label,
    description: tool.description,
    maxLevel: "act",
    operations: [],
  })),
  defaults: toolsConfig,
  repoWriteEnabled: false,
  mailSendEnabled: false,
  mailDomain: "siutindei.com",
  searchConfigured: true,
  dataApiConfigured: true,
  metaConfigured: false,
  storesConfigured: true,
  webConfigured: true,
};

export const boardOverviewFixture: BoardOverview = {
  settings: {
    schedule: { morningEnabled: true, eveningEnabled: true },
    defaultMode: "standup",
    defaultChair: "ceo",
    shareFinanceSummary: true,
    shareRepoSnapshot: true,
    models: { chat: "", standup: "", deepDive: "" },
    dailyBudgetUsd: 15,
    tools: toolsConfig,
    staff: { enabled: true, maxRunningTasks: 6, dailyBudgetUsd: 20, dutiesEnabled: false },
    review: { digestTo: "founder@example.com", digestHourHkt: 7, sampleSize: 8 },
    catalog: { autoImport: false, microBatchEnabled: false },
    dmarc: {
      enabled: true,
      knownSenderDomains: [],
      spoofAlertCount: 20,
      silenceDays: 3,
      expectedPolicy: { p: "quarantine", pct: 100, sp: "" },
    },
    boundaries: DEFAULT_BOARD_BOUNDARIES,
    phase2: { minutesPerWeek: 600, headlineFromTemplate: false, pausedDuties: ["target-qualify"] },
  },
  charter: {
    vision: "Siu Tin Dei is the place Hong Kong parents go first to find and book activities for their children.",
    mission: "Get to a live, revenue-generating product on a founder's evenings and weekends.",
  },
  brief: { markdown: "# Brief\n\nSeptember cohort: 12 providers onboarded, 3 paying.\n\n- Pricing page live\n- FPS reference pending" },
  members: BOARD_PERSONA_DEFAULTS.map((p) => ({
    id: p.id,
    title: p.title,
    shortName: p.shortName,
    focusAreas: p.focusAreas,
    kpisOwned: p.kpisOwned,
    vision: p.vision,
    mission: p.mission,
    mandate: p.mandate,
    displayName: p.shortName,
    defaults: { vision: p.vision, mission: p.mission, mandate: p.mandate },
    isOverridden: { vision: false, mission: false, mandate: false, displayName: false },
    profileHash: `hash-${p.id}`,
  })),
  chairDefault: "ceo", strategy: { thesis: "Parents find a Saturday activity in one search.", bets: [{ id: "bet-search", hypothesis: "Search clicks move listing views.", metric: "searchClicks", target: "unread until D5", readOn: "2026-12-18", kill: "No click growth in four weeks", owner: "cmo", next: "Connect Search Console" }], stopped: [], learned: [], compact: "Parents find a Saturday activity in one search. Search clicks move listing views. [searchClicks]", version: 1 },
  openActionCount: 2,
  runningMeeting: null,
  latestMeeting: boardMeetingsFixture[0],
  usageToday: { promptTokens: 18200, completionTokens: 3900, totalTokens: 22100, cost: 0.41, calls: 9, budgetUsd: 15 },
  models: { chat: "openai/gpt-4.1-mini", standup: "openai/gpt-4.1", deepDive: "anthropic/claude-sonnet-4", strategy: "anthropic/claude-sonnet-4", memo: "anthropic/claude-sonnet-4" },
  repoSnapshot: {
    repo: "lx-software-ltd/siutindei",
    fetchedAt: isoDaysAgo(0),
    openIssuesCount: 14,
    docs: ["README.md", "docs/architecture.md"],
    commits: 25,
    ci: { name: "Test", status: "completed", conclusion: "success" },
    chars: 48_000,
  },
  repoSnapshotEnabled: true,
  repoWriteEnabled: false,
  repo: "lx-software-ltd/siutindei",
  pendingApprovalCount: 1,
  toolsEnabled: true,
  unreadMailCount: 3,
  overdueInvoiceCount: 2,
  mail: {
    threadCount: 11,
    unreadCount: 3,
    domain: "siutindei.com",
    sendEnabled: true,
    inboundAddress: "siutindei-board@mail.example.com",
    sendHealth: {
      checkedAt: "2026-09-11T08:00:00.000Z",
      identityVerified: true,
      dkimStatus: "SUCCESS",
      mailFromDomain: "mail.siutindei.com",
      mailFromStatus: "SUCCESS",
      productionAccess: true,
      dailyQuota: 50000,
      sentLast24h: 12,
      errors: [],
    },
  },
  receivables: { outstandingHkd: 7200, overdue: 2 },
};

export const boardReceivablesFixture: BoardReceivablesPayload = {
  configured: true,
  invoices: [],
  subscriptions: [
    { id: "sub-1", organization_id: "org-1", status: "active", plan_name: "Listing Plus", price_hkd: 1200, renews_on: dateDaysAgo(-20), payer_contact: "contact#1" },
    { id: "sub-2", organization_id: "org-2", status: "past_due", plan_name: "Listing Basic", price_hkd: 600, renews_on: dateDaysAgo(3), payer_contact: "contact#2" },
  ],
  aging: {
    asOf: dateDaysAgo(0),
    outstandingHkd: 7200,
    dso: 19,
    buckets: {
      current: [
        { id: "inv-1", number: "STD-2026-031", amount_hkd: 1200, status: "issued", due_on: dateDaysAgo(-4), fps_reference: "STD2026031", subscription_id: "sub-1" },
      ],
      d7: [
        { id: "inv-2", number: "STD-2026-027", amount_hkd: 600, status: "overdue", due_on: dateDaysAgo(9), fps_reference: "STD2026027", subscription_id: "sub-2" },
      ],
      d21: [
        { id: "inv-3", number: "STD-2026-019", amount_hkd: 5400, status: "overdue", due_on: dateDaysAgo(24), fps_reference: "STD2026019" },
      ],
      d35: [],
    },
  },
};

function fixtureSeat(id: string, isActive: boolean): BoardSeat {
  const d = BOARD_STAFF_SEAT_DEFAULTS.find((s) => s.id === id);
  if (!d) throw new Error(`unknown seat ${id}`);
  return {
    id: d.id, operator: d.operator,
    reportsTo: d.reportsTo,
    title: d.title,
    modelTier: d.modelTier === "senior" ? "senior" : "desk",
    isActive,
    isActiveDefault: d.isActiveDefault,
    tools: d.tools,
    brief: d.brief,
    displayName: d.title,
    defaults: { brief: d.brief, displayName: d.title, modelTier: d.modelTier === "senior" ? "senior" : "desk" },
    isOverridden: { brief: false, displayName: false, isActive: true, modelTier: false },
    effectiveLevels: d.tools,
  };
}

export const boardStaffSeatsFixture: readonly BoardSeat[] = [
  fixtureSeat("support", true),
  fixtureSeat("provider-success", true),
  fixtureSeat("accountant", true),
];

function fixtureTask(
  taskId: string,
  status: BoardTask["status"],
  assignee: string,
  brief: string,
  extra: Partial<BoardTask> = {},
): BoardTask {
  return {
    taskId,
    status,
    assignee,
    assigneeKind: assignee === "cfo" ? "persona" : "seat",
    managerId: assignee === "cfo" ? "cfo" : "coo",
    origin: "owner",
    brief,
    deliverableType: "markdown",
    budgetUsd: 1,
    slaAt: isoDaysAgo(-1),
    step: status === "queued" ? 0 : 1,
    stepsUsed: status === "queued" ? 0 : 1,
    revisions: 0,
    usage: { promptTokens: 400, completionTokens: 120, cost: 0.02, calls: 2 },
    summary: status === "delivered" ? "Three largest costs listed." : "",
    evidence: status === "delivered" ? ["call-aws", "call-fin"] : [],
    openQuestions: [],
    confidence: status === "delivered" ? "high" : "",
    reviews: status === "delivered" || status === "review" || status === "needs_owner" ? 1 : 0,
    lastReview:
      status === "needs_owner" ? { verdict: "return", notes: "Need more evidence.", at: isoDaysAgo(0) } : null,
    createdAt: isoDaysAgo(1),
    updatedAt: isoDaysAgo(0),
    ...extra,
  };
}

export const boardTasksFixture: BoardTask[] = [
  fixtureTask("task-queued", "queued", "support", "Draft a reply to yesterday's parent email.", { eventRef: { kind: "mail", id: "th-parent", channel: "mail" } }),
  fixtureTask("task-running", "running", "cfo", "List our three biggest monthly costs from AWS and finance."),
  fixtureTask("task-review", "review", "provider-success", "Summarise the two warm provider threads."),
  fixtureTask("task-owner", "needs_owner", "accountant", "Reconcile last week's unmatched payments."),
  fixtureTask("task-done", "delivered", "cfo", "Month-end cost snapshot for the founder."),
  fixtureTask("task-failed", "failed", "engineer-1", "Complete backend integration and performance tuning.", {
    failureReason: "step limit",
    stepsUsed: 12,
    step: 12,
    managerId: "cto",
  }),
  fixtureTask("task-catalog", "awaiting_import", "content-marketer", "Founder directive — CATALOG MICRO-BATCH Eastern.", {
    deliverableType: "json",
    origin: "duty",
    managerId: "cmo",
    eventRef: { kind: "catalog-micro-batch", id: "catalog:eastern", districtId: "eastern", district: "Eastern" },
    importPhase: "pending",
    acceptedAt: isoDaysAgo(0),
    importPreview: {
      ok: true,
      taskId: "task-catalog",
      district: "Eastern",
      importEnabled: false,
      configured: true,
      dryRun: { ok: true, mode: "local", accepted: 1, skipped: 0, errors: [] },
      payload: {
        organizations: [{ name: "Quarry Bay Park Playground", category_name: "Outdoor activity", area_name: "Eastern" }],
      },
    },
  }),
  fixtureTask("task-catalog-imported", "delivered", "content-marketer", "Founder directive — CATALOG MICRO-BATCH Islands.", {
    deliverableType: "json",
    origin: "duty",
    managerId: "cmo",
    eventRef: { kind: "catalog-micro-batch", id: "catalog:islands", districtId: "islands", district: "Islands" },
    importPhase: "imported",
    importedAt: isoDaysAgo(2),
    importResult: { failedActivities: 1, results: [{ type: "activities", status: "failed" }] },
  }),
  fixtureTask("task-catalog-invalid", "needs_owner", "content-marketer", "Founder directive — CATALOG MICRO-BATCH Islands.", {
    deliverableType: "json",
    origin: "duty",
    managerId: "cmo",
    importPhase: "invalid",
    revalidateAttempts: 3,
    eventRef: { kind: "catalog-micro-batch", id: "catalog:islands-parked", districtId: "islands", district: "Islands" },
    openQuestions: ["automatic re-validation stopped after 3 attempts; Preview or Requeue to try again"],
    importPreview: {
      ok: false,
      taskId: "task-catalog-invalid",
      district: "Islands",
      importEnabled: true,
      configured: true,
      dryRun: {
        ok: false,
        mode: "remote",
        accepted: 0,
        skipped: 0,
        errors: [],
        results: [{ type: "organizations", key: "Discovery Bay Playground", status: "failed" }],
      },
      payload: { organizations: [{ name: "Discovery Bay Playground", category_name: "Outdoor activity", area_name: "Islands" }] },
    },
  }),
  fixtureTask("task-catalog-collision", "needs_owner", "content-marketer", "Founder directive — CATALOG MICRO-BATCH Wan Chai.", {
    deliverableType: "json",
    origin: "duty",
    managerId: "cmo",
    importPhase: "collision",
    eventRef: { kind: "catalog-micro-batch", id: "catalog:wan-chai", districtId: "wan-chai", district: "Wan Chai" },
    openQuestions: ["siutindei would update existing organisations: Kidz Club"],
    importPreview: {
      ok: true,
      taskId: "task-catalog-collision",
      district: "Wan Chai",
      importEnabled: false,
      configured: true,
      dryRun: {
        ok: true,
        mode: "remote",
        accepted: 1,
        skipped: 0,
        errors: [],
        wouldUpdate: ["Kidz Club"],
        results: [{ type: "organizations", key: "Kidz Club", status: "updated" }],
      },
      payload: { organizations: [{ name: "Kidz Club", category_name: "Indoor fun", area_name: "Wan Chai" }] },
    },
  }),
  fixtureTask("task-hpar01", "waiting_subtask", "support", "Verify visitor sources without web access.", {
    helpTaskIds: ["task-hchd01"],
    blockedOn: ["task-hchd01"],
    parkedReason: "waiting on help task task-hchd01",
  }),
  fixtureTask("task-hchd01", "running", "data-analyst", "Need: GA4 sessions and referrers for the parent task.", {
    parentTaskId: "task-hpar01",
    origin: "task",
    managerId: "cio",
  }),
];

export const boardStaffFixture: BoardStaffPayload = {
  enabled: true,
  envEnabled: true,
  seats: boardStaffSeatsFixture,
  counts: {
    queued: 1,
    running: 2,
    waiting_approval: 0,
    waiting_subtask: 1,
    review: 1,
    returned: 0,
    delivered: 2,
    needs_owner: 1,
    failed: 1,
    cancelled: 0,
  },
};

export const boardHoldsFixture: readonly BoardHold[] = [
  {
    holdId: "hold-post-1",
    status: "scheduled",
    actionClass: "publish",
    classKey: "publish:facebook",
    personaId: "cmo",
    displayName: "Maya",
    op: "meta_propose_post",
    toolId: "meta",
    arguments: { message: "Saturday swimming in Sha Tin — book on Siu Tin Dei.", reason: "Weekly spotlight." },
    summary: "Propose Page post", approvedBy: "mock-owner",
    createdAt: isoDaysAgo(0),
    executeAt: new Date(TODAY.getTime() + 20 * 3_600_000).toISOString(),
  },
];

export const boardLessonsFixture: BoardLesson[] = [
  {
    lessonId: "lsn-1",
    kind: "veto",
    subject: "cmo",
    classKey: "publish:facebook",
    what: "Propose Page post",
    instruction: "Always name the district and the date in the first sentence.",
    confirmed: false, vetoUntil: "2099-01-01T00:00:00.000Z",
    createdAt: isoDaysAgo(0),
  },
];

export const boardBreakersFixture: BoardBreaker[] = [
  { name: "budget", tripped: false, reason: "" },
];

export const boardMailThreadsFixture: BoardMailThread[] = [
  {
    threadId: "aaaaaaaaaaaaaaaaaaaa",
    mailbox: "hello@siutindei.com",
    subject: "Saturday swimming availability",
    participants: ["parent@example.com"],
    firstMessageAt: isoDaysAgo(1),
    lastMessageAt: isoDaysAgo(0),
    lastDirection: "in",
    lastFrom: "parent@example.com",
    lastFromName: "Alex Parent",
    messageCount: 2,
    unread: true,
    hasAttachments: false,
    snippet: "Is there a space this Saturday?",
    disposition: "",
  },
  {
    threadId: "bbbbbbbbbbbbbbbbbbbb",
    mailbox: "hello@siutindei.com",
    subject: "Report Domain: siutindei.com",
    participants: ["noreply@amazonses.com"],
    firstMessageAt: isoDaysAgo(2),
    lastMessageAt: isoDaysAgo(2),
    lastDirection: "in",
    lastFrom: "noreply@amazonses.com",
    lastFromName: "Amazon SES",
    messageCount: 1,
    unread: false,
    hasAttachments: false,
    snippet: "This is an automated DMARC aggregate report.",
    disposition: "archived",
    archivedReason: "no-action sender noreply",
  },
];

export const boardReviewFixture: BoardReviewSnapshot = {
  date: dateDaysAgo(0),
  compiledAt: isoDaysAgo(0),
  narrative: "Three parent threads closed. One Facebook post is waiting out its hold. Spend is inside the staff cap.", memo: "Pace is unread on search. Three parent threads closed. Stop carrying items with no owner.",
  headlineTemplate: "Delivered 1, 1 still running, 1 blocked. Holds executed 0 and vetoed 0. Staff spend was 0.12 USD of a 20.00 USD budget.",
  digestHtml:
    "<h1>Siu Tin Dei daily review</h1><h2>Headline numbers</h2><ul><li>Three parent threads closed. One Facebook post is waiting out its hold. Spend is inside the staff cap.</li><li>Delivered 1 · running 1 · blocked 1.</li><li>Catalog: 6 districts imported, 2 ≥ 50%, next Islands.</li></ul><h2>On hold, executing soon</h2><ul><li>Propose Page post · publish:facebook</li></ul><h2>Escalations</h2><ul><li>Reconcile last week's unmatched payments. (accountant)</li></ul>",
  headline: {
    tasks: { delivered: 1, running: 1, blocked: 1 },
    messagesByChannel: { mail: 2, meta: 1 },
    holds: { executed: 0, vetoed: 0 },
    spend: { boardUsd: 0.4, staffUsd: 0.12, budgetUsd: 20 },
    pipeline: { qualifiedThisWeek: 1, weeklyTarget: 50, listed: 0, stalled: 1 },
    content: { scheduledNext7: 1, emptyChannels: 1, drafted: 1 },
    listings: { activities: 12, providers: 6, lowCompleteness: 1, error: "" },
    signings: { count: 2, stalled: 1, error: "" },
    mail: { replied: 2, archived: 1, open: 1 },
    catalog: { ready: 1, importedDistricts: 6, completeDistricts: 2, nextDistrict: "Islands", failedActivityRows: 0, revalidateExhausted: 1 },
  },
  holdsDue: [...boardHoldsFixture],
  escalations: [
    { taskId: "task-owner", assignee: "accountant", brief: "Reconcile last week's unmatched payments." },
  ],
  sample: boardReviewSampleFixture,
  breakers: [],
  suggestions: [{ classKey: "publish:facebook", actions: 32, vetoes: 0, rate: 0, eligibleForPromotion: true, shouldDemote: false }],
  assisted: [
    {
      contentId: "cnt-xhs",
      status: "scheduled",
      channel: "assisted_xiaohongshu",
      pillar: "activity spotlight",
      slotAt: isoDaysAgo(0),
      copyZh: "沙田週末玩樂",
      copyEn: "Saturday play in Sha Tin",
    },
  ],
  market: {
    changes: [
      {
        changeId: "chg-1",
        watchId: "watch-1",
        url: "https://kiztopia.example/pricing",
        kind: "pricing",
        summary: "Saturday class price rose from $280 to $320.",
        createdAt: isoDaysAgo(1),
        beforeDigest: "Saturday class $280",
        afterDigest: "Saturday class $320",
      },
    ],
    latestBrief: { taskId: "task-review", status: "review", summary: "Weekly market brief", createdAt: isoDaysAgo(0) },
  },
  promotion: [],
  engineering: [
    {
      taskId: "task-ci",
      prNumber: 501,
      ciState: "failure",
      ciFixRounds: 1,
      ciFixMax: BOARD_CODE_CI_FIX_MAX_ROUNDS,
      reviewRounds: 0,
      reviewMax: 3,
      failureLine: "unknown area_name",
      canRevise: false,
    },
  ],
  dmarc: {
    line: "DMARC (reports received in the last 24 h): 142 messages, 98.6 % aligned, 2 orgs reporting. Last Google report 2026-09-22 09:12 HKT. 1 finding: unknown source 203.0.113.9 (14 msgs, spf fail, dkim fail)",
    findings: [
      {
        fingerprint: "unknown_source_failing:203.0.113.9",
        severity: "medium",
        summary: "unknown source 203.0.113.9 (14 msgs, spf fail, dkim fail)",
      },
    ],
  },
  configGaps: [
    {
      gapId: "weekly-attribution",
      week: "2026-W37",
      reason: "GA4 is not configured. Skipped duty weekly-attribution for data-analyst.",
      at: isoDaysAgo(0),
    },
  ],
};

export const boardProgressFixture: BoardProgressSnapshot = {
  fetchedAt: isoDaysAgo(0),
  listings: {
    activities: 12,
    launchTarget: 1000,
    providers: 6,
    stores: 4,
    completenessAvg: 0.45,
    hasPhotoAvg: 0.2,
    hasPriceAvg: 0.4,
    hasScheduleAvg: 0.3,
    hasGeoAvg: 0.9,
    byDistrict: [
      { label: "Sha Tin", activities: 12, providers: 4, stores: 4, completenessAvg: 0.8, hasPhotoAvg: 0.5, hasPriceAvg: 0.8, hasScheduleAvg: 0.8, hasGeoAvg: 1 },
      { label: "Tai Po", activities: 0, providers: 2, stores: 0, completenessAvg: 0.1, hasPhotoAvg: 0, hasPriceAvg: 0, hasScheduleAvg: 0, hasGeoAvg: 0.4 },
    ],
    funnel7d: { listingViews: 20, leads: 3, bookings: 1 },
    gaps: [{ kind: "district", label: "Tai Po", detail: "0 listings · completeness 10%" }],
  },
  signings: {
    count: 2,
    byOnboardingStep: { photos: 1, live: 1 },
    bySubscription: { incomplete: 1, active: 1 },
    stalled: [{ id: "org-1", name: "Sha Tin Playhouse", step: "photos", status: "incomplete", daysSinceLastEdit: 18, signedUpOn: "2026-08-01" }],
  },
  partnerships: {
    byStage: { discovered: 0, qualified: 1, contacted: 1, listed: 0 },
    qualifiedThisWeek: 1,
    weeklyTarget: 50,
    needsContact: 1,
    stalled: [{ id: "pros-stall", name: "Tai Po Hall", stage: "contacted", district: "Tai Po" }],
  },
  content: {
    byStatus: { drafted: 1, scheduled: 2 },
    scheduledNext7: 1,
    emptyChannels: ["instagram"],
    stalledDrafts: [{ id: "cnt-old", channel: "facebook", status: "drafted", slotAt: isoDaysAgo(5), title: "Old draft" }],
    horizonDays: 7,
  },
  bottlenecks: [
    { id: "listings-gap", area: "listings", severity: "warning", summary: "Listing gap in Tai Po: 0 listings · completeness 10%", section: "progress" },
    { id: "signings-stalled", area: "signings", severity: "warning", summary: "1 vendor onboarding(s) idle ≥ 7 days (e.g. Sha Tin Playhouse on photos)", section: "receivables" },
    { id: "partnerships-target", area: "partnerships", severity: "danger", summary: "Partnership pipeline 1 this week vs target 50", section: "pipeline" },
    { id: "content-empty", area: "content", severity: "warning", summary: "No posts scheduled in the next 7 days on instagram", section: "content" },
  ],
};

export const boardWatchesFixture: BoardWatch[] = [
  {
    watchId: "watch-1",
    name: "Kiztopia",
    kind: "competitor",
    urls: ["https://kiztopia.example/pricing", "https://kiztopia.example/"],
    appIds: { ios: "123456789" },
    socialHandles: [],
    createdAt: isoDaysAgo(10),
    pages: [{ url: "https://kiztopia.example/pricing", emptyBody: false, lastFetchedAt: isoDaysAgo(0), status: 200 }],
  },
  {
    watchId: "watch-listings",
    name: "Classbee Tung Chung",
    kind: "listingsIndex",
    urls: ["https://classbee.example/activities/area/tung_chung"],
    district: "Islands",
    createdAt: isoDaysAgo(2),
  },
  {
    watchId: "watch-candidate",
    name: "New Kids Lab",
    kind: "candidate",
    urls: ["https://newkidslab.example/"],
    seenWeeks: ["2026-W36"],
    createdAt: isoDaysAgo(7),
  },
];

export { boardProspectsFixture } from "./prospectFixtures";

export const boardOutreachStatsFixture: BoardOutreachStats = {
  sent: 12,
  bounces: 0,
  complaints: 0,
  bounceRate: 0,
  complaintRate: 0,
  replies: 1,
  dailyCap: 20,
  capRaisedAt: isoDaysAgo(10),
  identityVerified: false,
  breaker: { name: "outreach", tripped: false },
  history: [{ date: dateDaysAgo(0), sent: 2, bounces: 0, complaints: 0 }],
};

export const boardSequenceFixture = (type: string): BoardSequence => ({
  type,
  steps: [
    {
      dayOffset: 0,
      subjectEn: `A free listing for {name} on Siu Tin Dei`,
      subjectZh: `邀請 {name} 免費登上小天地`,
      bodyEn: "Who we are. {fitNote} Free listing. {signupUrl}",
      bodyZh: "我們是誰。{fitNote} 免費上架。{signupUrl}",
    },
  ],
});

export const boardChangesFixture: BoardChangeNote[] = [
  {
    changeId: "chg-1",
    watchId: "watch-1",
    watchName: "Kiztopia",
    url: "https://kiztopia.example/pricing",
    kind: "pricing",
    summary: "Saturday class price rose from $280 to $320.",
    createdAt: isoDaysAgo(1),
    beforeDigest: "Saturday class $280",
    afterDigest: "Saturday class $320",
  },
];

function contentItem(contentId: string, channel: string, status: string, slotAt: string, extra: Partial<BoardContentItem> = {}): BoardContentItem {
  return { contentId, channel, status, slotAt, pillar: "activity spotlight", template: "spotlight", copyEn: "Saturday play in Sha Tin", copyZh: "沙田週末玩樂", ...extra };
}

export const boardContentFixture: BoardContentItem[] = [
  contentItem("cnt-1", "facebook", "scheduled", isoDaysAgo(-1)),
  contentItem("cnt-fb-live", "facebook", "published", isoDaysAgo(1), { pillar: "neighbourhood", copyEn: "", copyZh: "赤柱週末好去處", platformPostId: "122100000000000001" }),
  contentItem("cnt-xhs", "assisted_xiaohongshu", "scheduled", isoDaysAgo(0)),
];

export function boardTaskDetailFixture(taskId: string): BoardTaskDetailPayload | null {
  const task = boardTasksFixture.find((t) => t.taskId === taskId);
  if (!task) return null;
  return {
    task,
    steps:
      task.status === "queued"
        ? []
        : [{ seq: 1, plan: task.taskId === "task-review" ? "Wrote the provider summary." : "Looked up AWS and finance totals.", callIds: task.taskId === "task-review" ? ["call-finish-1"] : ["call-aws"], usage: { cost: 0.01, calls: 1 }, at: isoDaysAgo(0) }],
    reviews: task.reviews
      ? [{ seq: 1, verdict: task.lastReview?.verdict ?? "accept", notes: task.lastReview?.notes ?? "Looks good.", at: isoDaysAgo(0), by: "manager" }]
      : [],
    deliverable:
      task.taskId === "task-catalog"
        ? '{"district":"Eastern","organisations":[{"name_en":"Quarry Bay Park Playground","type":"playground","verified_fields":["name_en","type"]}]}'
        : task.status === "queued" || task.status === "running"
          ? ""
          : "# Costs\n\n- AWS Lambda\n- OpenRouter\n- SES",
    deliverableUrl: "",
  };
}

export const awsUsageFixture: AwsBillingPayload = {
  from: "2026-08-01",
  to: "2026-08-31",
  currency: "USD",
  payer: { id: "lxSoftware", label: "LX Software" },
  source: "cost-explorer",
  costAllocationTags: ["Organization", "Project"],
  total: { usd: 858.69 },
  companies: [
    {
      id: "lxSoftware",
      label: "LX Software",
      usd: 3.88,
      share: 0.0045,
      projects: [
        { id: "(untagged)", label: "(untagged)", usd: 1.82 },
        { id: "Admin Console", label: "Admin Console", usd: 1.65 },
        { id: "Admin Portal", label: "Admin Portal", usd: 0.4 },
        { id: "Public Website", label: "Public Website", usd: 0.01 },
      ],
    },
    {
      id: "evolveSprouts",
      label: "Evolve Sprouts",
      usd: 434.12,
      share: 0.5056,
      projects: [
        { id: "Backend", label: "Backend", usd: 432.37 },
        { id: "Public Website", label: "Public Website", usd: 0.91 },
        { id: "Marketing", label: "Marketing", usd: 0.4 },
        { id: "(untagged)", label: "(untagged)", usd: 0.4 },
        { id: "Admin Website", label: "Admin Website", usd: 0.04 },
      ],
    },
    {
      id: "siuTinDei",
      label: "Siu Tin Dei",
      usd: 420.64,
      share: 0.4899,
      projects: [{ id: "Siu Tin Dei", label: "Siu Tin Dei", usd: 420.64 }],
    },
    { id: "findingAlpha", label: "Finding Alpha", usd: 0, share: 0, projects: [] },
    { id: "unallocated", label: "Unallocated", usd: 0.05, share: 0.0001, projects: [{ id: "(untagged)", label: "(untagged)", usd: 0.05 }] },
  ],
};

export const openrouterUsageFixture: OpenRouterUsagePayload = {
  from: "2026-09-01",
  to: "2026-09-08",
  currency: "USD",
  payer: { id: "lxSoftware", label: "LX Software" },
  total: {
    promptTokens: 42400,
    completionTokens: 9400,
    totalTokens: 38800,
    cost: 2.86,
    calls: 29,
  },
  apps: [
    {
      id: "statement-parser",
      label: "Statement parser",
      title: "LX Admin - Statement parser",
      referer: "https://admin.lx-software.com/finance/parse-statement",
      repo: "lx-software-ltd/lx-software",
      keyName: "lxsoftware:statement-parser",
      meteredHere: true,
      ingestUsage: false,
      promptTokens: 23000,
      completionTokens: 5200,
      totalTokens: 15200,
      cost: 0.74,
      calls: 9,
      owners: [
        {
          id: "hillmarton",
          label: "32 Hillmarton",
          promptTokens: 4200,
          completionTokens: 400,
          totalTokens: 4600,
          cost: 0.18,
          calls: 2,
        },
        {
          id: "lxSoftware",
          label: "LX Software",
          promptTokens: 8800,
          completionTokens: 800,
          totalTokens: 5000,
          cost: 0.31,
          calls: 3,
        },
        {
          id: "siuTinDei",
          label: "Siu Tin Dei",
          promptTokens: 10000,
          completionTokens: 4000,
          totalTokens: 5600,
          cost: 0.25,
          calls: 4,
        },
      ],
    },
    {
      id: "executive-board",
      label: "Executive Board",
      title: "LX Admin - Executive Board",
      referer: "https://admin.lx-software.com/siutindei/board",
      repo: "lx-software-ltd/lx-software",
      keyName: "lxsoftware:executive-board",
      meteredHere: true,
      ingestUsage: false,
      promptTokens: 18200,
      completionTokens: 3900,
      totalTokens: 22100,
      cost: 1.41,
      calls: 9,
      owners: [
        {
          id: "siuTinDei",
          label: "Siu Tin Dei",
          promptTokens: 18200,
          completionTokens: 3900,
          totalTokens: 22100,
          cost: 1.41,
          calls: 9,
        },
      ],
    },
    {
      id: "evolvesprouts",
      label: "Evolve Sprouts",
      title: "Evolve Sprouts",
      referer: "https://evolvesprouts.com",
      repo: "lx-software-ltd/evolvesprouts",
      keyName: "lxsoftware:evolvesprouts",
      meteredHere: false,
      ingestUsage: true,
      promptTokens: 1200,
      completionTokens: 300,
      totalTokens: 1500,
      cost: 0.42,
      calls: 6,
      owners: [
        {
          id: "evolvesprouts",
          label: "Evolve Sprouts",
          promptTokens: 1200,
          completionTokens: 300,
          totalTokens: 1500,
          cost: 0.42,
          calls: 6,
        },
      ],
    },
    {
      id: "siutindei",
      label: "Siu Tin Dei",
      title: "Siu Tin Dei",
      referer: "https://siutindei.com",
      repo: "lx-software-ltd/siutindei",
      keyName: "lxsoftware:siutindei",
      meteredHere: false,
      ingestUsage: true,
      promptTokens: 0,
      completionTokens: 0,
      totalTokens: 0,
      cost: 0,
      calls: 0,
      owners: [],
    },
    {
      id: "or-key:scratch",
      label: "scratch",
      title: "",
      referer: "",
      repo: "",
      keyName: "",
      meteredHere: false,
      ingestUsage: true,
      promptTokens: 100,
      completionTokens: 20,
      totalTokens: 120,
      cost: 0.11,
      calls: 2,
      owners: [
        {
          id: "or-key:scratch",
          label: "scratch",
          promptTokens: 100,
          completionTokens: 20,
          totalTokens: 120,
          cost: 0.11,
          calls: 2,
        },
      ],
    },
    {
      id: "openrouter-other",
      label: "Other",
      title: "",
      referer: "",
      repo: "",
      keyName: "",
      meteredHere: false,
      ingestUsage: true,
      promptTokens: 400,
      completionTokens: 80,
      totalTokens: 480,
      cost: 0.18,
      calls: 3,
      owners: [
        {
          id: "openrouter-other",
          label: "Other",
          promptTokens: 400,
          completionTokens: 80,
          totalTokens: 480,
          cost: 0.18,
          calls: 3,
        },
      ],
    },
  ],
  pull: {
    ok: true,
    reason: "",
    pulledAt: "2026-09-22T06:00:00Z",
    apps: [
      { id: "evolvesprouts", status: "updated", days: 22 },
      { id: "siutindei", status: "no_usage", days: 0 },
      { id: "or-key:scratch", status: "updated", days: 22 },
      { id: "openrouter-other", status: "updated", days: 22 },
    ],
  },
};
