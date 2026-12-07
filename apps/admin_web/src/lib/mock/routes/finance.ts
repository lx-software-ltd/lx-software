import type { MockCtx } from "./types";
import {
  FINANCE_LIST_KEYS,
  fxRates,
  json,
  mirroredBookFromPath,
  parseBody,
  quotes,
  state,
} from "./context";
import type { FinancePersistedState, HouseFinanceData, HouseStatementLine } from "../../financeModel";
import type { MirroredBookSummary } from "../../mirroredBook";
import { STATEMENT_BOOK_LABELS, type StatementBookKey } from "../../financeTypes";
import {
  MOVABLE_EXPENSE_BOOKS,
  isMirroredStatementBook,
  isStatementBookKey,
  statementBookApiPath,
} from "../../statementOwners";

export function handleF0(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  if (!(p === "/v1/admin/finance" && method === "GET")) return null;
  return json(state.finance);
}

export function handleF1(ctx: MockCtx): Response | null {
  const url = ctx.url;
  const p = ctx.path;
  if (!(p === "/v1/admin/finance/quotes")) return null;
  return quotes(url);
}

export function handleF2(ctx: MockCtx): Response | null {
  const url = ctx.url;
  const p = ctx.path;
  if (!(p === "/v1/admin/fx/rates")) return null;
  return fxRates(url);
}

export function handleF3(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  const init = ctx.init;
  if (!(p === "/v1/admin/finance/hillmarton" || p === "/v1/admin/finance/morrison")) return null;

      const house = p.slice("/v1/admin/finance/".length) as "hillmarton" | "morrison";
      if (method === "PUT") {
        const data = parseBody(init) as unknown as HouseFinanceData;
        state.finance = { ...state.finance, [house]: data };
      }
      return json({ data: state.finance[house] });
    return null;
}

function bookSlug(key: StatementBookKey): string {
  return statementBookApiPath(key).slice("/v1/admin/".length);
}

export function handleMoveExpense(ctx: MockCtx): Response | null {
  if (!(ctx.path === "/v1/admin/finance/move-expense" && ctx.method === "POST")) return null;
  const body = parseBody(ctx.init);
  const from = typeof body.from === "string" && isStatementBookKey(body.from) ? body.from : null;
  const to = typeof body.to === "string" && isStatementBookKey(body.to) ? body.to : null;
  const lineId = typeof body.lineId === "string" ? body.lineId.trim() : "";
  if ((from && isMirroredStatementBook(from)) || (to && isMirroredStatementBook(to))) {
    const mirrored = from && isMirroredStatementBook(from) ? from : to;
    const label = mirrored ? STATEMENT_BOOK_LABELS[mirrored] : "This book";
    return json(
      { message: `${label} records come from the product database and cannot be edited here.` },
      403,
    );
  }
  if (!from || !to || !MOVABLE_EXPENSE_BOOKS.includes(from) || !MOVABLE_EXPENSE_BOOKS.includes(to)) {
    return json({ message: "from and to must be Finding Alpha, LX Software, or Siu Tin Dei" }, 400);
  }
  if (from === to) return json({ message: "Choose a different book" }, 400);
  if (!lineId) return json({ message: "lineId is required" }, 400);
  const source = state.books[bookSlug(from)];
  const dest = state.books[bookSlug(to)];
  const line = source?.lines.find((item) => item.id === lineId);
  if (!source || !line) return json({ message: "Expense not found" }, 404);
  if (line.type !== "expenditure") return json({ message: "Only an expense can be moved" }, 400);
  if (dest?.lines.some((item) => item.id === lineId)) {
    return json({ message: "That expense is already on the destination book" }, 409);
  }
  const nextDest = dest ?? {
    defaultCurrency: "HKD" as const,
    float: { amount: 0, currency: "HKD" as const },
    lines: [] as HouseStatementLine[],
  };
  state.books[bookSlug(from)] = { ...source, lines: source.lines.filter((item) => item.id !== lineId) };
  state.books[bookSlug(to)] = { ...nextDest, lines: [...nextDest.lines, line] };
  return json({ from, to, line });
}

export function handleF4(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  const init = ctx.init;
  if (!(p.startsWith("/v1/admin/finance/"))) return null;

      const listKey = FINANCE_LIST_KEYS[p.slice("/v1/admin/finance/".length)];
      if (listKey) {
        if (method === "PUT") {
          const body = parseBody(init);
          state.finance = {
            ...state.finance,
            [listKey]: body[listKey] ?? state.finance[listKey],
            ...(body.expenseIncomeAllocationPercents
              ? { expenseIncomeAllocationPercents: body.expenseIncomeAllocationPercents }
              : {}),
          } as FinancePersistedState;
        }
        return json({
          [listKey]: state.finance[listKey],
          expenseIncomeAllocationPercents: state.finance.expenseIncomeAllocationPercents,
        });
      }
    return null;
}

export function handleF5(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  const mirrored = mirroredBookFromPath(p);
  if (!(mirrored && mirrored.rest === "summary" && method === "GET")) return null;

      return json(
        state.mirrorSummaries[mirrored.key] ?? {
          configured: false,
          syncedAt: null,
          lastAttemptAt: null,
          pendingSince: null,
          syncError: null,
          outstandingByCurrency: {},
          openInvoices: 0,
          submittedExpenses: 0,
          paidExpenses: 0,
          skippedUnsupportedCurrency: 0,
          skippedIncomplete: 0,
          skippedIncompleteRows: [],
        },
      );
    return null;
}

export function handleF6(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  const mirrored = mirroredBookFromPath(p);
  if (!(mirrored && mirrored.rest === "sync" && method === "POST")) return null;

      const current = state.mirrorSummaries[mirrored.key];
      const now = new Date().toISOString();
      const next: MirroredBookSummary = {
        configured: current?.configured ?? true,
        syncedAt: now,
        lastAttemptAt: now,
        pendingSince: null,
        syncError: null,
        outstandingByCurrency: { ...(current?.outstandingByCurrency ?? {}) },
        openInvoices: current?.openInvoices ?? 0,
        submittedExpenses: current?.submittedExpenses ?? 0,
        paidExpenses: current?.paidExpenses ?? 0,
        skippedUnsupportedCurrency: current?.skippedUnsupportedCurrency ?? 0,
        skippedIncomplete: current?.skippedIncomplete ?? 0,
        skippedIncompleteRows: current?.skippedIncompleteRows ?? [],
      };
      state.mirrorSummaries[mirrored.key] = next;
      return json(next);
    return null;
}

export function handleF7(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  const mirrored = mirroredBookFromPath(p);
  if (!(
    mirrored &&
    (method === "PUT" || (method === "POST" && mirrored.rest === "parse-statement"))
  )) return null;

      return json(
        {
          message: `${STATEMENT_BOOK_LABELS[mirrored.key]} records come from the product database and cannot be edited here.`,
        },
        403,
      );
    return null;
}

export function handleF8(ctx: MockCtx): Response | null {
  const method = ctx.method;
  const p = ctx.path;
  const init = ctx.init;
  const slug = p.startsWith("/v1/admin/") ? p.slice("/v1/admin/".length) : p.slice(1);
  const book = state.books[slug];
  if (!(book)) return null;

      if (method === "PUT") {
        state.books[slug] = parseBody(init) as unknown as HouseFinanceData;
      }
      return json({ data: state.books[slug] });
    return null;
}
