// Every figure the landing page prints, copied from the evaluation reports. landing.test.ts fails if any of these
// drifts from eval/reports/*.json, so the page never shows a number the reports do not hold.
export const FIG = {
  watch: {
    trips: 60,
    caught: 113,
    events: 113,
    lagDays: 1.5,
    fixesProved: 31,
    avoidedLakh: 38.8, // (cancel-and-refund penalties − penalties paid) / 1e5, one decimal
    savedLakh: 3.1, // price drops captured / 1e5, one decimal
    priceDrops: 75,
    upgradesSold: 25,
    upgradeOffers: 69,
    fewerCallsPct: 76, // rounded
    handledAuto: 253,
    issues: 366,
  },
  // the exact totals behind the value calculator (How it works): rates per simulated trip, scaled by the user's inputs
  sim: {
    bookedValue: 14311340,
    savingsCaptured: 314250,
    split: { traveller: 188550, agent: 78562, platform: 47138 },
    upsellValue: 38940,
    agentMarkup: 3479,
    penaltiesPaid: 86810,
    cancelRefundPenalties: 3966260,
    neededAnAgent: 42,
    apiCostSurely: 7940.75,
    apiCostDaily: 38317.25,
  },
  impact: {
    affected: 58,
    keptPct: 98.5,
    surelyLakh: 29.2,
    cancelCrore: 1.04,
  },
} as const;
