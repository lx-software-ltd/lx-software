import { boardOverviewFixture, boardReviewFixture } from "../fixtures";
import { json, parseBody } from "./context";
import type { MockCtx } from "./types";

type SampleAsk = {
  id: string;
  ask: string;
  line: string;
  due: string;
  recommendation: string;
  status: string;
  answer?: string;
};

const asks: SampleAsk[] = [
  {
    id: "ask-draft",
    ask: "Draft the pricing note",
    line: "Silence by 2026-12-13 18:00: the board goes ahead. Draft the pricing note",
    due: "2026-12-13 18:00",
    recommendation: "Draft it.",
    status: "open",
  },
];

export function handleReviewFront(ctx: MockCtx): Response | null {
  if (ctx.method !== "GET" || ctx.path !== "/v1/admin/siutindei/board/review") return null;
  return json({
    review: {
      ...boardReviewFixture,
      memo: boardReviewFixture.memo,
      scoreboard: [
        "Web sessions, last 7 days: 32. Target: none. Pace: no target.",
        "Founder minutes used this week: 40. Cap: 600. Room: 560.",
        "Search clicks: needs D5.",
        "Pages indexed: needs D5.",
      ].join("\n"),
      openAsks: asks.filter((ask) => ask.status === "open"),
      actionDrops: [{ title: "Post the WhatsApp update" }],
      lessonBlocks: [],
      dutyYield: { "weekly-kpi-pack": { delivered: 1, returned: 3, blocked: 0, spendUsd: 0.12 } },
    },
  });
}

export function handleSettingsStrategy(ctx: MockCtx): Response | null {
  if (ctx.method !== "PUT" || ctx.path !== "/v1/admin/siutindei/board/settings") return null;
  const body = parseBody(ctx.init) as { strategy?: { thesis?: string } };
  if (body.strategy && typeof body.strategy === "object") {
    const current = boardOverviewFixture.strategy;
    const thesis = String(body.strategy.thesis ?? current?.thesis ?? "");
    Object.assign(boardOverviewFixture, {
      strategy: {
        thesis,
        bets: current?.bets ?? [],
        stopped: current?.stopped ?? [],
        learned: current?.learned ?? [],
        compact: thesis || current?.compact || "",
      },
    });
  }
  return null;
}

export function handleAskAnswer(ctx: MockCtx): Response | null {
  const match = /^\/v1\/admin\/siutindei\/board\/asks\/([^/]+)\/answer$/.exec(ctx.path);
  if (!match || ctx.method !== "POST") return null;
  const body = parseBody(ctx.init);
  const text = String(body.answer ?? body.text ?? "").trim();
  if (!text) return json({ message: "answer must be yes, no, or a line of text" }, 400);
  const ask = asks.find((row) => row.id === decodeURIComponent(match[1] ?? ""));
  if (!ask) return json({ message: "Ask not found" }, 404);
  if (ask.status === "answered") return json({ message: "This ask is already answered" }, 409);
  ask.status = "answered";
  ask.answer = text;
  return json({ ask });
}
