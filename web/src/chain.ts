export type ServiceState = "up" | "down" | "unknown";

export interface ChainState {
  gateway: ServiceState;
  solver: ServiceState;
  detail: string;
}

export interface HelloResult {
  status: number;
  body: unknown;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/**
 * Turns the gateway's /api/hello response into a chain status.
 * Nothing in the body is trusted until it has been checked (validation at the boundary).
 */
export function describeChain(result: HelloResult | null): ChainState {
  if (result === null) {
    return { gateway: "down", solver: "unknown", detail: "The gateway did not respond." };
  }

  const solver = result.status === 200 && isRecord(result.body) ? result.body.solver : undefined;
  const smoke = isRecord(solver) && isRecord(solver.cpsat_smoke) ? solver.cpsat_smoke.status : undefined;

  if (
    !isRecord(solver) ||
    solver.status !== "ok" ||
    typeof solver.ortools !== "string" ||
    typeof smoke !== "string"
  ) {
    return { gateway: "up", solver: "down", detail: "The solver is unavailable." };
  }

  return { gateway: "up", solver: "up", detail: `OR-Tools ${solver.ortools} · CP-SAT ${smoke}` };
}

export async function fetchChain(signal?: AbortSignal): Promise<ChainState> {
  try {
    const response = await fetch("/api/hello", { signal });
    const body: unknown = await response.json().catch(() => null);
    return describeChain({ status: response.status, body });
  } catch (error) {
    if (signal?.aborted) throw error;
    return describeChain(null);
  }
}
