import type { Bootstrap, Coverage, Query, Situation } from "./types";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* keep the status text */
    }
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export function fetchBootstrap(): Promise<Bootstrap> {
  return getJson("/api/bootstrap");
}

function toParams(query: object): URLSearchParams {
  return new URLSearchParams(Object.entries(query).map(([key, value]) => [key, String(value)]));
}

export function fetchCoverage(query: Pick<Query, "team_id" | "map" | "side">): Promise<Coverage> {
  return getJson(`/api/coverage?${toParams(query)}`);
}

export function fetchSituation(query: Query): Promise<Situation> {
  return getJson(`/api/situation?${toParams(query)}`);
}
