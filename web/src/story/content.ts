// Static content of /story with no side effects, so the drift test (story.test.ts) can import it in Node.

/* ---------- images: one map, swap paths here when real photos arrive ---------- */
export const IMG = {
  rome: "/images/surely/rome.jpg",
  florence: "/images/surely/florence.jpg",
  paris: "/images/surely/paris.jpg",
  barcelona: "/images/surely/barcelona.jpg",
  amsterdam: "/images/surely/amsterdam.jpg",
  kyoto: "/images/surely/kyoto.jpg",
  istanbul: "/images/surely/istanbul.jpg",
  dubai: "/images/surely/dubai.jpg",
  cloudsNight: "/images/surely/clouds-night.jpg",
  skyGolden: "/images/surely/sky-golden.jpg",
} as const;
export type ImgKey = keyof typeof IMG;

/* sources of the published (not ours) figures, each checked against the source: docs/CITATIONS.md */
export const CITE = {
  travelPlanner: "https://arxiv.org/abs/2402.01622",
  atlas: "https://proceedings.iclr.cc/paper_files/paper/2026/file/6c78ae0c1140902bf3a430b1725bcc4e-Paper-Conference.pdf",
  openSymbolic: "https://www.opensymbolic.ai/blog/travelplanner-benchmark",
  hao: "https://arxiv.org/abs/2404.11891",
} as const;

/* console script (taken from the recorded MCP session, eval/reports/mcp_session.json) */
export const LOG: ReadonlyArray<readonly [cls: "p" | "ok" | "no", prefix: string, text: string]> = [
  ["p", "> ", "tools/list"],
  ["ok", "< ok       ", "apply_repair, book_trip, cancel_item, check_itinerary, explain_options, get_boo…"],
  ["p", "> ", 'plan_trip  {"request":"Paris, Rome and Barcelona for 9 nights, 2 adults, budget 5 lakh r…'],
  ["ok", "< ok       ", "cheapest: INR 261,360, 14/14 checks passed; best_experience: INR 298,140, 14/14…"],
  ["p", "> ", 'propose_repair  {"booking_id":"BK-0001","disruption":{"kind":"city_closed","city":"PAR",…'],
  ["ok", "< ok       ", "status ok, proposal RP-0001, 4 items kept, 8 changed, 14/14 checks passed"],
  ["p", "> ", 'apply_repair  {"proposal_id":"RP-0001","approval_token":""}'],
  ["no", "! refused  ", "approval_required: approval token required"],
];
