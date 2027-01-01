import type { MockRoute } from "./types";
import * as admin from "./admin";
import * as finance from "./finance";
import * as banking from "./banking";
import * as board from "./board";
import * as messages from "./messages";
import * as calendar from "./calendar";
import * as content from "./content";
import * as companyBrief from "./companyBrief";
import * as social from "./social";
import * as linkedin from "./linkedin";
import * as resume from "./resume";
import * as boardGate from "./boardGate";

const modules = { admin, finance, banking, board, calendar, content, companyBrief, linkedin, resume, messages, social };

export const mockRoutes: readonly MockRoute[] = [
  {
    pattern: /^\/v1\/admin\/lx-software\/resume/,
    handler: modules.resume.handleResume,
  },
  {
    pattern: /^\/v1\/admin\/lx-software\/linkedin/,
    handler: modules.linkedin.handleLinkedIn,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA0,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA1,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA2,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA3,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA4,
  },
  {
    method: "GET",
    pattern: /.*/,
    handler: modules.finance.handleF0,
  },
  {
    pattern: /.*/,
    handler: modules.finance.handleF1,
  },
  {
    pattern: /.*/,
    handler: modules.finance.handleF2,
  },
  {
    pattern: /.*/,
    handler: modules.finance.handleF3,
  },
  {
    method: "POST",
    pattern: /^\/v1\/admin\/finance\/move-expense$/,
    handler: modules.finance.handleMoveExpense,
  },
  {
    method: "GET",
    pattern: /^\/v1\/admin\/finance\/history$/,
    handler: modules.finance.handleFinanceHistory,
  },
  {
    pattern: new RegExp('^/v1/admin/finance/'),
    handler: modules.finance.handleF4,
  },
  {
    method: "GET",
    pattern: /.*/,
    handler: modules.finance.handleF5,
  },
  {
    method: "POST",
    pattern: /.*/,
    handler: modules.finance.handleF6,
  },
  {
    pattern: /.*/,
    handler: modules.finance.handleF7,
  },
  {
    pattern: /.*/,
    handler: modules.finance.handleF8,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA5,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA6,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA7,
  },
  {
    pattern: /.*/,
    handler: modules.admin.handleA8,
  },
  {
    pattern: /.*/,
    handler: modules.banking.handleB0,
  },
  {
    pattern: /.*/,
    handler: modules.banking.handleB1,
  },
  {
    pattern: /.*/,
    handler: modules.banking.handleB2,
  },
  {
    pattern: /.*/,
    handler: modules.banking.handleB3,
  },
  {
    pattern: /.*/,
    handler: modules.messages.handleMessages,
  },
  {
    pattern: /^\/v1\/admin\/siutindei\/board(\/brief)?$/,
    handler: modules.companyBrief.handleCompanyBrief,
  },
  {
    pattern: /.*/,
    handler: modules.board.handleB0,
  },
  {
    method: "PUT",
    pattern: new RegExp('^/v1/admin/siutindei/board/settings$'),
    handler: boardGate.handleSettingsStrategy,
  },
  {
    method: "PUT",
    pattern: new RegExp('^/v1/admin/siutindei/board/settings$'),
    handler: modules.board.handleB1,
  },
  {
    method: "GET",
    pattern: new RegExp('^/v1/admin/siutindei/board/calendar$'),
    handler: modules.calendar.handleCalendarList,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/calendar$'),
    handler: modules.calendar.handleCalendarCreate,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/calendar/seed$'),
    handler: modules.calendar.handleCalendarSeed,
  },
  {
    method: "PUT",
    pattern: new RegExp('^/v1/admin/siutindei/board/calendar/'),
    handler: modules.calendar.handleCalendarItem,
  },
  {
    method: "DELETE",
    pattern: new RegExp('^/v1/admin/siutindei/board/calendar/'),
    handler: modules.calendar.handleCalendarItem,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/actions$'),
    handler: modules.board.handleB2,
  },
  {
    method: "PUT",
    pattern: new RegExp('^/v1/admin/siutindei/board/actions/'),
    handler: modules.board.handleB3,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/approvals$'),
    handler: modules.board.handleB4,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/approvals/'),
    handler: modules.social.handleApprovalDecision,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/meetings$'),
    handler: modules.board.handleB5,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/tools$'),
    handler: modules.board.handleB6,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/tools/calls$'),
    handler: modules.board.handleB7,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/updates$'),
    handler: modules.board.handleB8,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/receivables$'),
    handler: modules.board.handleB9,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/mail$'),
    handler: modules.board.handleB10,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/mail/'),
    handler: modules.board.handleB11,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/mail/selftest$'),
    handler: modules.board.handleB12,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/staff$'),
    handler: modules.board.handleB13,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/staff/tick$'),
    handler: modules.board.handleB14,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/staff/'),
    handler: modules.board.handleB15,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/tasks$'),
    handler: modules.board.handleB16,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/tasks/'),
    handler: modules.board.handleB17,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/holds$'),
    handler: modules.board.handleB18,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/holds/veto\\-class$'),
    handler: modules.board.handleB19,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/holds/'),
    handler: modules.board.handleB20,
  },
  {
    method: "PUT",
    pattern: new RegExp('^/v1/admin/siutindei/board/boundaries$'),
    handler: modules.board.handleB21,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/ramp$'),
    handler: modules.board.handleB22,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/ramp/'),
    handler: modules.board.handleB23,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/code/staging$'),
    handler: modules.board.handleB24,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/code/sync\\-staging$'),
    handler: modules.board.handleB25,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/preview$'),
    handler: modules.board.handleB26,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/import$'),
    handler: modules.board.handleB27,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/skip$'),
    handler: modules.board.handleB28,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/requeue$'),
    handler: modules.board.handleB29,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/reimport$'),
    handler: modules.board.handleB30,
  },
  {
    method: "GET",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/sources$'),
    handler: modules.board.handleB31,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/bulk/'),
    handler: modules.board.handleB32,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/bulk/'),
    handler: modules.board.handleB33,
  },
  {
    method: "GET",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/candidates$'),
    handler: modules.board.handleB34,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/candidates/bulk$'),
    handler: modules.board.handleB35,
  },
  {
    method: "POST",
    pattern: /.*/,
    handler: modules.admin.handleA9,
  },
  {
    method: "POST",
    pattern: /.*/,
    handler: modules.admin.handleA10,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/catalog/discovery/run$'),
    handler: modules.board.handleB36,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/code/promote$'),
    handler: modules.board.handleB37,
  },
  {
    method: "GET",
    pattern: new RegExp('^/v1/admin/siutindei/board/review$'),
    handler: boardGate.handleReviewFront,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/asks/[^/]+/answer$'),
    handler: boardGate.handleAskAnswer,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/review$'),
    handler: modules.board.handleB38,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/progress$'),
    handler: modules.board.handleB39,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/review/sample/'),
    handler: modules.board.handleB40,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/lessons$'),
    handler: modules.board.handleB41,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/lessons/'),
    handler: modules.board.handleB42,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/lessons/'),
    handler: modules.board.handleB43,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/breakers$'),
    handler: modules.board.handleB44,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/breakers/'),
    handler: modules.board.handleB45,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/watchlist$'),
    handler: modules.board.handleB46,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/watchlist/'),
    handler: modules.board.handleB47,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/changes$'),
    handler: modules.board.handleB48,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/prospects$'),
    handler: modules.board.handleB49,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/prospects/import$'),
    handler: modules.board.handleB50,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/prospects/'),
    handler: modules.board.handleB51,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/prospects/'),
    handler: modules.board.handleB52,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/outreach/stats$'),
    handler: modules.board.handleB53,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/sequences/'),
    handler: modules.board.handleB54,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/content$'),
    handler: modules.social.handleContentRequestApproval,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/content$'),
    handler: modules.board.handleB55,
  },
  {
    method: "GET",
    pattern: new RegExp('^/v1/admin/siutindei/board/content/'),
    handler: modules.social.handleContentCreative,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/content/'),
    handler: modules.board.handleB56,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/content/'),
    handler: modules.board.handleB57,
  },
  {
    method: "POST",
    pattern: new RegExp('^/v1/admin/siutindei/board/content/'),
    handler: modules.content.handleContentDeletePost,
  },
  {
    pattern: new RegExp('^/v1/admin/siutindei/board/content/'),
    handler: modules.board.handleB58,
  },
];
