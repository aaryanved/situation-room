"""Turn the scripted games into GRID-shaped events and ability-supplement lines.

The events use the field paths the 2026 starter feed actually uses: kill
positions at `state.game.position`, buy state on `round-ended-freezetime`,
weapon keys on `stateDelta.round.weaponKills`, ability id on `target.id`.
Plant events do not name a site. Positions fall inside the original schematic
so the ingester can label them. A decoy map is rolled back with
`series-!started-game` and must not survive ingest.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from situation_room.geometry import Bounds, denormalise, load_schematics
from situation_room.synthetic.plans import NW_ID, NW_NAME, GamePlan, RoundPlan

ABANDONED_GAME_ID = "syn-g-abandoned"

NW_ROSTER = (
    ("syn-p-moss", "Moss", "killjoy", "Killjoy"),
    ("syn-p-kettle", "Kettle", "viper", "Viper"),
    ("syn-p-pylon", "Pylon", "omen", "Omen"),
    ("syn-p-naiad", "Naiad", "sova", "Sova"),
    ("syn-p-bramble", "Bramble", "jett", "Jett"),
)

OPP_NAMES = ("Wren", "Cinder", "Quill", "Harbor", "Loom")
OPP_AGENTS = (
    ("sage", "Sage"),
    ("cypher", "Cypher"),
    ("raze", "Raze"),
    ("skye", "Skye"),
    ("phoenix", "Phoenix"),
)

CASTS = {
    "killjoy": ("alarmbot", "ABILITY_1"),
    "viper": ("toxic-screen", "ABILITY_2"),
    "omen": ("dark-cover", "ABILITY_2"),
    "sova": ("recon-bolt", "GRENADE"),
    "jett": ("cloudburst", "ABILITY_1"),
    "sage": ("barrier-orb", "GRENADE"),
    "cypher": ("trapwire", "GRENADE"),
    "raze": ("paint-shells", "GRENADE"),
    "skye": ("guiding-light", "GRENADE"),
    "phoenix": ("hot-hands", "GRENADE"),
}


@dataclass(frozen=True)
class Player:
    player_id: str
    name: str
    agent_id: str
    agent_name: str
    team_id: str
    team_name: str


@dataclass
class Kit:
    gun_id: str
    gun_name: str
    loadout: int
    armor: int
    money: int


@dataclass
class SeriesFile:
    series_id: str
    event: str
    stage: str
    scheduled_start: str
    teams_label: str
    envelopes: list[dict] = field(default_factory=list)
    supplements: list[dict] = field(default_factory=list)


def roster_for(team_id: str, team_name: str) -> tuple[Player, ...]:
    if team_id == NW_ID:
        return tuple(Player(pid, name, agent, agent_name, team_id, team_name) for pid, name, agent, agent_name in NW_ROSTER)
    slug = team_id.removeprefix("syn-team-")
    return tuple(
        Player(f"syn-p-{slug}-{index}", OPP_NAMES[index], agent, agent_name, team_id, team_name)
        for index, (agent, agent_name) in enumerate(OPP_AGENTS)
    )


def _kit(kind: str) -> Kit:
    table = {
        "classic": Kit("classic", "Classic", 0, 0, 800),
        "sheriff": Kit("sheriff", "Sheriff", 800, 0, 200),
        "bulldog": Kit("bulldog", "Bulldog", 2450, 25, 150),
        "vandal": Kit("vandal", "Vandal", 4300, 50, 0),
        "operator": Kit("operator", "Operator", 6100, 50, 0),
    }
    return table[kind]


def _kit_for(plan: RoundPlan, player: Player, nw: bool) -> Kit:
    if plan.economy == "pistol":
        return _kit("classic")
    if plan.economy == "anti-eco":
        if nw and plan.operator and player.agent_id == "jett":
            return _kit("operator")
        return _kit("vandal") if nw else _kit("sheriff")
    if plan.economy == "full":
        if nw and plan.operator and player.agent_id == "jett":
            return _kit("operator")
        return _kit("vandal")
    if plan.economy == "force":
        return _kit("bulldog") if nw else _kit("vandal")
    if plan.economy == "eco":
        return _kit("sheriff") if nw else _kit("vandal")
    raise ValueError(plan.economy)


def _player_state(player: Player, kit: Kit, alive: bool, pos: tuple[float, float] | None) -> dict:
    items = [{"id": kit.gun_id, "name": kit.gun_name, "type": "weapon"}]
    if kit.armor:
        items.append(
            {
                "id": "heavy-armor" if kit.armor >= 50 else "light-armor",
                "name": "Armor",
                "type": "armor",
            }
        )
    state = {
        "id": player.player_id,
        "name": player.name,
        "alive": alive,
        "money": kit.money,
        "loadoutValue": kit.loadout,
        "currentArmor": kit.armor,
        "character": {"id": player.agent_id, "name": player.agent_name},
        "inventory": {"items": items},
    }
    if pos is not None:
        state["position"] = {"x": pos[0], "y": pos[1]}
    return state


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class _Emitter:
    def __init__(self, game: GamePlan, start: datetime):
        self.game = game
        self.clock = start
        self.seq = 1
        self.event_n = 0
        self.envelopes: list[dict] = []
        self.supplements: list[dict] = []
        self.rng = random.Random(game.game_id)
        diagram = load_schematics()[game.map_name]
        if diagram.bounds is None:
            raise RuntimeError(game.map_name)
        self.bounds: Bounds = diagram.bounds
        self.regions = {region.name: (region.x, region.y, region.w, region.h) for region in diagram.regions}
        self.nw = roster_for(NW_ID, NW_NAME)
        self.opp = roster_for(game.opponent_id, game.opponent_name)

    def _advance(self, seconds: float) -> datetime:
        self.clock += timedelta(seconds=seconds)
        return self.clock

    def _eid(self) -> str:
        self.event_n += 1
        return f"{self.game.game_id}-e{self.event_n}"

    def _emit(self, event: dict) -> None:
        self.envelopes.append(
            {
                "id": f"{self.game.series_id}-env-{self.seq}",
                "correlationId": f"{self.game.series_id}-corr",
                "occurredAt": _iso(self.clock),
                "seriesId": self.game.series_id,
                "sequenceNumber": self.seq,
                "synthetic": True,
                "events": [event],
            }
        )
        self.seq += 1

    def _world(self, nx: float, ny: float) -> tuple[float, float]:
        x, y = denormalise(nx, ny, self.bounds)
        return round(x, 1), round(y, 1)

    def _jitter(self, region: str) -> tuple[float, float]:
        x, y, w, h = self.regions[region]
        nx = x + w * (0.12 + 0.76 * self.rng.random())
        ny = y + h * (0.12 + 0.76 * self.rng.random())
        return self._world(nx, ny)

    def _center(self, region: str) -> tuple[float, float]:
        x, y, w, h = self.regions[region]
        return self._world(x + w / 2.0, y + h / 2.0)

    def _region_for(self, plan: RoundPlan) -> str:
        if plan.pattern in {"a-hit", "a-retake"}:
            return "A"
        if plan.pattern in {"b-hit", "b-retake"}:
            return "B"
        if plan.pattern == "mid":
            return "Mid"
        return "A"

    def _game_state(self, attackers: tuple[Player, ...], defenders: tuple[Player, ...], score: dict[str, int], alive: dict[str, bool], positions: dict[str, tuple[float, float]], plan: RoundPlan) -> dict:
        def team_block(players: tuple[Player, ...], side: str) -> dict:
            return {
                "id": players[0].team_id,
                "name": players[0].team_name,
                "side": "attacker" if side == "attack" else "defender",
                "score": score.get(players[0].team_id, 0),
                "players": [
                    _player_state(
                        player,
                        _kit_for(plan, player, player.team_id == NW_ID),
                        alive.get(player.player_id, True),
                        positions.get(player.player_id),
                    )
                    for player in players
                ],
            }

        return {
            "id": self.game.game_id,
            "startedAt": self.game.scheduled_start,
            "map": {
                "name": self.game.map_name,
                "bounds": {
                    "min": {"x": self.bounds.min_x, "y": self.bounds.min_y},
                    "max": {"x": self.bounds.max_x, "y": self.bounds.max_y},
                },
            },
            "teams": [
                team_block(attackers, "attack"),
                team_block(defenders, "defense"),
            ],
        }

    def _series_state(self, game_state: dict, valid: bool = True) -> dict:
        return {"id": self.game.series_id, "valid": valid, "games": [game_state]}

    def emit_round(self, number: int, plan: RoundPlan, score_for: int, score_against: int) -> None:
        if plan.side == "attack":
            attackers, defenders = self.nw, self.opp
        else:
            attackers, defenders = self.opp, self.nw
        score = {NW_ID: score_for, self.game.opponent_id: score_against}
        alive = {player.player_id: True for player in self.nw + self.opp}
        region = self._region_for(plan)
        game_state = self._game_state(attackers, defenders, score, alive, {}, plan)
        round_key = f"{self.game.game_id}-r{number}"
        self._emit(
            {
                "id": self._eid(),
                "type": "game-started-round",
                "action": "started",
                "actor": {
                    "type": "game",
                    "id": self.game.game_id,
                    "state": game_state,
                    "stateDelta": {"segments": [{"id": round_key, "type": "round", "sequenceNumber": number}]},
                },
                "target": {"type": "round", "id": round_key, "state": {"sequenceNumber": number}},
                "includesFullState": True,
                "seriesState": self._series_state(game_state),
            }
        )
        self._advance(25)
        self._emit(
            {
                "id": self._eid(),
                "type": "round-ended-freezetime",
                "action": "ended",
                "actor": {"type": "round", "id": round_key, "state": {}},
                "target": {"type": "freezetime", "id": f"{round_key}-freeze"},
                "includesFullState": True,
                "seriesState": self._series_state(game_state),
            }
        )
        dead_before: list[Player] = []
        if plan.pattern in {"a-hit", "b-hit", "a-retake", "b-retake"} and plan.man_diff != 0:
            victims = list(self.nw if plan.man_diff < 0 else self.opp)
            dead_before = victims[: abs(plan.man_diff)]
        killers_pool = list(self.opp if plan.man_diff < 0 else self.nw)
        for index, victim in enumerate(dead_before):
            killer = killers_pool[index % len(killers_pool)]
            self._kill(killer, victim, region, first=index == 0)
            alive[victim.player_id] = False
            self._advance(3)

        planted = plan.pattern in {"a-hit", "b-hit", "a-retake", "b-retake"}
        if planted:
            self._advance(8)
            planter = next(player for player in attackers if alive[player.player_id])
            plant_at = self._center(region)
            positions = {player.player_id: self._jitter(region) for player in self.nw + self.opp}
            positions[planter.player_id] = plant_at
            planted_state = self._game_state(attackers, defenders, score, alive, positions, plan)
            self._emit(
                {
                    "id": self._eid(),
                    "type": "player-completed-plantBomb",
                    "action": "completed",
                    "actor": {
                        "type": "player",
                        "id": planter.player_id,
                        "state": {"name": planter.name, "game": {"position": {"x": plant_at[0], "y": plant_at[1]}}},
                    },
                    "target": {"type": "plantBomb", "id": "spike", "state": {}},
                    "includesFullState": True,
                    "seriesState": self._series_state(planted_state),
                }
            )
            self._casts(plan, region, alive, prefer=("killjoy", "viper", "omen"))
            self._trade(plan, region, alive)
        else:
            opener = self.nw[0]
            victim = self.opp[0]
            self._advance(12)
            self._kill(opener, victim, region, first=True)
            self._casts(plan, region, alive, prefer=("sova",))
        self._advance(10)
        winner = NW_ID if plan.nw_wins else self.game.opponent_id
        win_type = _win_type(plan)
        self._emit(
            {
                "id": self._eid(),
                "type": "team-won-round",
                "action": "won",
                "actor": {
                    "type": "team",
                    "id": winner,
                    "stateDelta": {"round": {"winType": win_type}},
                },
                "target": {"type": "round", "id": round_key},
                "includesFullState": False,
            }
        )
        self._advance(8)

    def _kill(self, killer: Player, victim: Player, region: str, first: bool) -> None:
        kx, ky = self._jitter(region)
        vx, vy = self._jitter(region)
        kit = _kit_for(self._plan_of_killer(killer), killer, killer.team_id == NW_ID)
        self._emit(
            {
                "id": self._eid(),
                "type": "player-killed-player",
                "action": "killed",
                "actor": {
                    "type": "player",
                    "id": killer.player_id,
                    "state": {"name": killer.name, "game": {"position": {"x": kx, "y": ky}}},
                    "stateDelta": {
                        "round": {"firstKill": first, "weaponKills": {kit.gun_id: 1}},
                        "game": {"weaponKills": {kit.gun_id: 1}},
                    },
                },
                "target": {
                    "type": "player",
                    "id": victim.player_id,
                    "state": {"name": victim.name, "game": {"position": {"x": vx, "y": vy}}},
                },
                "includesFullState": False,
            }
        )

    def _plan_of_killer(self, killer: Player) -> RoundPlan:
        return self._current_plan

    def _casts(self, plan: RoundPlan, region: str, alive: dict[str, bool], prefer: tuple[str, ...]) -> None:
        chosen = [player for player in self.nw if player.agent_id in prefer and alive[player.player_id]]
        if plan.side == "defense":
            chosen = chosen[:3]
        else:
            chosen = chosen[:2]
        extra = next((player for player in self.opp if alive[player.player_id]), None)
        if extra is not None:
            chosen.append(extra)
        center = self._center(region)
        for player in chosen:
            ability, slot = CASTS[player.agent_id]
            x, y = self._jitter(region)
            dx, dy = center[0] - x, center[1] - y
            dz = 0.12 * math.hypot(dx, dy)
            mag = math.hypot(dx, dy, dz) or 1.0
            view = {"x": dx / mag, "y": dy / mag, "z": dz / mag}
            position = {"x": x, "y": y, "z": 40.0}
            event_id = self._eid()
            self._emit(
                {
                    "id": event_id,
                    "type": "player-used-ability",
                    "action": "used",
                    "actor": {
                        "type": "player",
                        "id": player.player_id,
                        "state": {"name": player.name, "game": {"position": {"x": x, "y": y}}},
                    },
                    "target": {"type": "ability", "id": ability, "state": {"slot": slot}},
                    "includesFullState": False,
                }
            )
            self.supplements.append(
                {
                    "series_id": self.game.series_id,
                    "game_id": self.game.game_id,
                    "grid_event_id": event_id,
                    "in_grid": True,
                    "occurred_at": _iso(self.clock),
                    "player_id": player.player_id,
                    "ability": ability,
                    "slot": slot,
                    "charges_consumed": 1,
                    "frame_before": {
                        "offset_ms": -48,
                        "position": {"x": x - 12, "y": y - 8, "z": 40},
                        "view": view,
                        "velocity": {"x": 180, "y": 40, "z": 0},
                    },
                    "frame_after": {
                        "offset_ms": 72,
                        "position": {"x": x + 18, "y": y + 10, "z": 40},
                        "view": view,
                        "velocity": {"x": 160, "y": 30, "z": 0},
                    },
                    "interpolated": {"weight": 0.4, "position": position, "view": view, "velocity": {"x": 170, "y": 35, "z": 0}},
                    "quality": "ok",
                    "synthetic": True,
                }
            )
            self._advance(0.4)

    def _trade(self, plan: RoundPlan, region: str, alive: dict[str, bool]) -> None:
        nw_alive = [player for player in self.nw if alive[player.player_id]]
        opp_alive = [player for player in self.opp if alive[player.player_id]]
        if not nw_alive or not opp_alive:
            return
        bramble = next((player for player in nw_alive if player.agent_id == "jett"), nw_alive[0])
        self._advance(4)
        self._current_plan = plan
        self._kill(bramble, opp_alive[0], region, first=plan.man_diff == 0)
        if len(opp_alive) > 1 and len(nw_alive) > 1:
            self._advance(2)
            self._kill(opp_alive[1], nw_alive[0], region, first=False)

    def play(self, rounds: list[tuple[int, RoundPlan, int, int]]) -> None:
        self._current_plan = rounds[0][1]
        for number, plan, score_for, score_against in rounds:
            self._current_plan = plan
            self.emit_round(number, plan, score_for, score_against)


def _win_type(plan: RoundPlan) -> str:
    planted = plan.pattern in {"a-hit", "b-hit", "a-retake", "b-retake"}
    if not planted:
        return "opponentEliminated"
    attackers_won = (plan.side == "attack" and plan.nw_wins) or (plan.side == "defense" and not plan.nw_wins)
    if attackers_won:
        return "bombExploded"
    return "bombDefused"


def _feed_edge(series_id: str, seq: int, when: datetime, kind: str, valid: bool | None) -> dict:
    state = {"id": series_id}
    if valid is not None:
        state["valid"] = valid
        state["games"] = []
    action = "started" if kind == "grid-started-feed" else "ended"
    return {
        "id": f"{series_id}-env-{seq}",
        "correlationId": f"{series_id}-corr",
        "occurredAt": _iso(when),
        "seriesId": series_id,
        "sequenceNumber": seq,
        "synthetic": True,
        "events": [
            {
                "id": f"{series_id}-{kind}",
                "type": kind,
                "action": action,
                "actor": {"type": "grid", "id": "feed", "state": {}},
                "target": {"type": "feed", "id": series_id},
                "includesFullState": valid is not None,
                "seriesState": state,
            }
        ],
    }


def _rollback(series_id: str, game_id: str, seq: int, when: datetime) -> dict:
    return {
        "id": f"{series_id}-env-{seq}",
        "correlationId": f"{series_id}-corr",
        "occurredAt": _iso(when),
        "seriesId": series_id,
        "sequenceNumber": seq,
        "synthetic": True,
        "events": [
            {
                "id": f"{series_id}-rollback",
                "type": "series-!started-game",
                "action": "!started",
                "actor": {"type": "series", "id": series_id, "state": {}},
                "target": {"type": "game", "id": game_id},
                "includesFullState": False,
            }
        ],
    }


def _decoy(game: GamePlan) -> GamePlan:
    rounds = (
        RoundPlan("defense", "anti-eco", 0, "b-retake", True, False),
        RoundPlan("defense", "anti-eco", 0, "b-retake", True, False),
    )
    return GamePlan(
        series_id=game.series_id,
        game_id=ABANDONED_GAME_ID,
        map_name=game.map_name,
        opponent_id=game.opponent_id,
        opponent_name=game.opponent_name,
        scheduled_start=game.scheduled_start,
        start_side="defense",
        rounds=rounds,
        rollback_decoy=False,
    )


def emit_game(game: GamePlan) -> SeriesFile:
    start = datetime.fromisoformat(game.scheduled_start.replace("Z", "+00:00"))
    produced = SeriesFile(
        series_id=game.series_id,
        event="Harbor Circuit",
        stage="Group",
        scheduled_start=game.scheduled_start,
        teams_label=f"{NW_NAME} vs {game.opponent_name}",
    )
    produced.envelopes.append(_feed_edge(game.series_id, 1, start, "grid-started-feed", None))
    seq_clock = start + timedelta(seconds=1)
    if game.rollback_decoy:
        decoy = _decoy(game)
        emitter = _Emitter(decoy, seq_clock)
        emitter.seq = 2
        emitter.play([(2, decoy.rounds[0], 0, 0), (3, decoy.rounds[1], 1, 0)])
        produced.envelopes.extend(emitter.envelopes)
        produced.supplements.extend(emitter.supplements)
        seq_clock = emitter.clock
        next_seq = emitter.seq
        produced.envelopes.append(_rollback(game.series_id, ABANDONED_GAME_ID, next_seq, seq_clock))
        seq_clock = seq_clock + timedelta(seconds=30)
        real_seq = next_seq + 1
    else:
        real_seq = 2
    emitter = _Emitter(game, seq_clock)
    emitter.seq = real_seq
    walked = []
    score_for = 0
    score_against = 0
    for number, plan in enumerate(game.rounds, start=1):
        walked.append((number, plan, score_for, score_against))
        if plan.nw_wins:
            score_for += 1
        else:
            score_against += 1
    emitter.play(walked)
    produced.envelopes.extend(emitter.envelopes)
    produced.supplements.extend(emitter.supplements)
    end_seq = emitter.seq
    produced.envelopes.append(_feed_edge(game.series_id, end_seq, emitter.clock, "grid-ended-feed", True))
    return produced


def emit_all(games: tuple[GamePlan, ...]) -> list[SeriesFile]:
    return [emit_game(game) for game in games]
