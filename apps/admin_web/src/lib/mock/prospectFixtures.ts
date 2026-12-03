import type { BoardProspect } from "../boardModel";

const today = new Date();
const isoDaysAgo = (days: number): string =>
  new Date(today.getTime() - days * 86_400_000).toISOString();

export const boardProspectsFixture: BoardProspect[] = [
  {
    prospectId: "pros-1",
    name: "Sha Tin Playhouse",
    type: "venue",
    district: "Sha Tin",
    stage: "qualified",
    source: "owner",
    website: "https://shatinplay.example",
    contact: "info@shatinplay.example",
    email: "info@shatinplay.example",
    score: 72,
    fitNote: "Indoor play space with a Saturday schedule.",
    touches: [],
    createdAt: isoDaysAgo(3),
  },
  {
    prospectId: "pros-2",
    name: "Stanley Swim Club",
    type: "community",
    district: "Southern",
    neighbour: "Stanley",
    stage: "qualified",
    source: "opendata",
    website: "https://stanleyswim.example",
    contact: null,
    score: 64,
    fitNote: "Needs a business email before outreach.",
    createdAt: isoDaysAgo(2),
  },
];
