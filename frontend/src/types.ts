export interface Query {
  team_id: string;
  map: string;
  side: string;
  economy: string;
  numbers: string;
  pressure: string;
  pattern: string;
}

export interface Provenance {
  kind: string;
  label: string;
  tournament: string | null;
  ingested_at: string | null;
  series_count: number;
  round_count: number;
  synthetic: boolean;
}

export interface TeamMap {
  name: string;
  rounds: number;
  schematic: boolean;
}

export interface Team {
  id: string;
  name: string;
  rounds: number;
  maps: TeamMap[];
}

export interface Preset {
  id: string;
  label: string;
  detail: string;
  query: Query;
}

export interface Bootstrap {
  provenance: Provenance;
  teams: Team[];
  filters: Record<string, string[]>;
  presets: Preset[];
  default_preset: string;
}

export interface CoverageCell {
  economy: string;
  pattern: string;
  n: number;
}

export interface Coverage {
  team_id: string;
  map: string;
  side: string;
  cells: CoverageCell[];
  other: number;
}

export interface Wilson {
  low: number;
  high: number;
  width: number;
  z: number;
}

export interface Cohort {
  n: number;
  wins: number;
  rate: number | null;
  wilson: Wilson | null;
  confidence: "weak" | "limited" | "solid" | string;
  headline: string;
  narrative: string;
  caution: string | null;
}

export interface Point {
  round_id: string;
  kind: string;
  nx: number;
  ny: number;
  aim_dx: number | null;
  aim_dy: number | null;
  victim_nx: number | null;
  victim_ny: number | null;
  relation: "us" | "them";
  agent: string | null;
  player: string | null;
  ability: string | null;
  slot: string | null;
  weapon: string | null;
  quality: string | null;
  in_grid: boolean;
  t_ms: number | null;
  opponent: string | null;
  round_number: number;
  won: boolean | null;
  victim: string | null;
}

export interface RoundRow {
  round_id: string;
  series_id: string;
  opponent: string;
  round_number: number;
  economy: string;
  numbers: string;
  pressure: string;
  pattern: string;
  man_diff: number;
  score_for: number;
  score_against: number;
  won: boolean | null;
  plant_site: string | null;
  loadout_for: number | null;
  loadout_against: number | null;
  scheduled_start: string | null;
  agents: string[];
  distance: number;
}

export interface Neighbour {
  round_id: string;
  distance: number;
  economy: string;
  numbers: string;
  pressure: string;
  pattern: string;
  man_diff: number;
  won: boolean | null;
  score_for: number;
  score_against: number;
  round_number: number;
  series_id: string;
  opponent: string;
  plant_site: string | null;
}

export interface Diagram {
  aligned: boolean;
  map?: string;
  source?: string;
  regions: { name: string; x: number; y: number; w: number; h: number }[];
  lines: { x1: number; y1: number; x2: number; y2: number }[];
  note: string;
}

export interface Situation {
  provenance: Provenance;
  query: Query;
  blocked: string | null;
  cohort: Cohort;
  agents: { name: string; rounds: number }[];
  operator_kills: number;
  diagram: Diagram | null;
  points: Point[];
  clusters: { nx: number; ny: number; n: number }[];
  rounds: RoundRow[];
  neighbours: Neighbour[];
}

export interface Layers {
  plants: boolean;
  ourKills: boolean;
  theirKills: boolean;
  ourDeaths: boolean;
  ourUtility: boolean;
  theirUtility: boolean;
  aim: boolean;
  operator: boolean;
}
