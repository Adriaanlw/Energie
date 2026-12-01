"""Alles samen: slaap, agenda, chronotype, wekplan, dagvoorspelling, herinneringen.

Gebruikt door de opdrachtregel en door de achtergronddienst (menubalk).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from . import config as cfg
from .advies import Advies, dagadvies
from .agenda import Verplichting, eerste_per_dag, laad_ics, laad_mac_agenda
from .chronotype import Chronotype, KlokStand, bepaal_chronotype, schat_klokstand
from .dag import Dagvoorspelling, analyse_nu, voorspel_dag
from .kalibratie import live_correctie
from .model import Parameters, kss_niveau
from .schema import PlanDag, maak_wekplan, natuurlijke_wektijd
from .slaap import Episode, laad_dagtotalen, laad_slaap

PLAN_DAGEN = 28
AGENDA_TERUG_DAGEN = 56


@dataclass
class Context:
    inst: cfg.Instellingen
    map: Path
    episodes: list[Episode]
    totalen: dict[str, dict[date, float]]  # daglicht, sport, stappen per dag
    verplichtingen: list[Verplichting]
    agenda_fout: Optional[str]
    chronotype: Optional[Chronotype]
    klok: KlokStand
    slaapbehoefte_u: float
    slaapbehoefte_bron: str
    wekplan: list[PlanDag]
    gemaakt: datetime = field(default_factory=datetime.now)

    def plan_voor(self, d: date) -> Optional[PlanDag]:
        return next((p for p in self.wekplan if p.datum == d), None)

    @property
    def params(self) -> Parameters:
        return Parameters() if self.inst.middagdip else Parameters(dip_amplitude=0.0)


def _slaapbron(inst: cfg.Instellingen, map_: Path) -> Path:
    return Path(inst.slaapbron).expanduser() if inst.slaapbron else map_ / "slaap"


def _laad_agenda(inst: cfg.Instellingen, van: date, tot: date) -> tuple[list[Verplichting], Optional[str]]:
    if not inst.agenda:
        return [], None
    try:
        if inst.agenda == "mac":
            return laad_mac_agenda(inst.tz, van, tot, inst.agenda_kalenders, inst.agenda_negeer), None
        return laad_ics(inst.agenda, inst.tz, van, tot, inst.agenda_negeer), None
    except Exception as e:  # agenda mag nooit de rest blokkeren
        return [], f"Agenda kon niet worden gelezen: {e}"


def bouw_context(inst: cfg.Instellingen, map_: Path, vandaag: Optional[date] = None) -> Context:
    vandaag = vandaag or datetime.now(inst.tz).date()
    bron = _slaapbron(inst, map_)
    episodes = laad_slaap(bron, inst.tz) if bron.exists() else []
    totalen = laad_dagtotalen(bron, inst.tz) if bron.exists() else {}

    verpl, fout = _laad_agenda(inst, vandaag - timedelta(days=AGENDA_TERUG_DAGEN), vandaag + timedelta(days=PLAN_DAGEN))
    eerste = eerste_per_dag(verpl)
    vrije_data = None
    if inst.agenda and fout is None:
        vrije_data = {
            vandaag - timedelta(days=i) for i in range(1, AGENDA_TERUG_DAGEN + 1)
        } - set(eerste)
    ct = bepaal_chronotype(episodes, tuple(inst.vrije_dagen), vrije_data=vrije_data)
    klok = schat_klokstand(episodes)

    if inst.slaapbehoefte_u:
        behoefte, bron_tekst = inst.slaapbehoefte_u, "ingesteld"
    elif ct and ct.vrije_nachten >= 4:
        behoefte, bron_tekst = max(6.5, min(9.5, ct.sd_vrij)), "geleerd uit je vrije dagen"
    else:
        behoefte, bron_tekst = 8.0, "standaard (nog niet genoeg gegevens)"

    if inst.wektijd:
        vast = cfg.uur_uit_tekst(inst.wektijd)
        natuurlijk = vast
    else:
        natuurlijk = natuurlijke_wektijd(ct.msfsc if ct else None, behoefte, klok.wakker)
    plan = maak_wekplan(
        vandaag,
        PLAN_DAGEN,
        natuurlijk,
        {d: v for d, v in eerste.items() if d >= vandaag},
        inst.voorbereiding_min,
        behoefte,
        inst.inslaaptijd_min,
        huidige_wektijd=klok.wakker if klok.nachten else None,
    )
    return Context(inst, map_, episodes, totalen, verpl, fout, ct, klok, behoefte, bron_tekst, plan)


def dagvoorspelling(ctx: Context, d: date) -> Dagvoorspelling:
    morgen = ctx.plan_voor(d + timedelta(days=1))
    bed = morgen.bedtijd if morgen else None
    return voorspel_dag(ctx.episodes, d, ctx.inst.tz, ctx.params, ctx.inst.kalibratie_obj, bedtijd_uren=bed)


def adviezen(ctx: Context, d: date) -> list[Advies]:
    plan = ctx.plan_voor(d)
    try:
        dip = dagvoorspelling(ctx, d).dip
    except Exception:
        dip = None
    return dagadvies(
        d,
        ctx.klok,
        ctx.inst.tz,
        ctx.inst.breedte,
        ctx.inst.lengte,
        ctx.slaapbehoefte_u,
        ctx.inst.inslaaptijd_min,
        plan.wektijd if plan else None,
        dip,
    )


# ---------------------------------------------------------------------------
HERINNER_ONDERWERPEN = {"Daglichtlamp", "Ochtendlicht", "Licht dimmen", "Naar bed"}
HERINNER_FASEN = {
    "ochtendpiek": "Je ochtendpiek begint: goed moment voor je moeilijkste werk.",
    "piek": "Je piek begint: goed moment voor je moeilijkste werk.",
    "middagdip": "Middagdip: routinewerk, even naar buiten, of een dutje als je wilt (10-20 min of ~90 min, uiterlijk 8 uur voor bedtijd).",
    "tweede piek": "Tweede piek: weer een goede periode voor geconcentreerd of creatief werk.",
}
VENSTER = timedelta(minutes=20)


class Planner:
    """Houdt de context vers en levert status + herinneringen voor de achtergronddienst."""

    def __init__(self, map_: Optional[Path] = None):
        self.map = map_ or cfg.data_map()
        self.inst = cfg.laad(self.map)
        self.ctx: Optional[Context] = None
        self.voorspelling: Optional[Dagvoorspelling] = None
        self._verstuurd: set[str] = set()
        self._dag: Optional[date] = None

    def ververs(self, nu: datetime, forceer: bool = False) -> None:
        verouderd = self.ctx is None or datetime.now() - self.ctx.gemaakt > timedelta(minutes=30)
        if forceer or verouderd or self._dag != nu.date():
            self.inst = cfg.laad(self.map)
            try:
                self.ctx = bouw_context(self.inst, self.map, nu.date())
                self.voorspelling = dagvoorspelling(self.ctx, nu.date())
            except Exception as e:  # nooit de dienst laten vallen op slechte gegevens
                print(f"Planner kon niet verversen: {e}", file=sys.stderr)
            if self._dag != nu.date():
                self._verstuurd.clear()
                self._dag = nu.date()

    def status(self, nu: datetime, gemeten: list[tuple[datetime, float]], gemeten_nu: Optional[float]) -> dict:
        self.ververs(nu)
        v = self.voorspelling
        if v is None:
            return {"kss": gemeten_nu, "bron": "camera" if gemeten_nu else None}
        corr = live_correctie(gemeten, v.curve.kss_op, nu) or 0.0
        n = analyse_nu(v, nu, corr)
        kss = gemeten_nu if gemeten_nu is not None else n.kss
        return {
            "kss": round(kss, 1),
            "niveau": kss_niveau(kss),
            "bron": "camera" if gemeten_nu is not None else "voorspelling",
            "kss_voorspeld": round(n.kss, 1),
            "fase": n.fase.naam if n.fase else None,
            "fase_tot": n.fase.tot if n.fase else None,
            "fase_uitleg": n.fase.uitleg if n.fase else None,
            "alert_tot": n.alert_tot,
            "slaperig_vanaf": n.slaperig_vanaf,
            "correctie": corr,
            "bedtijd": v.bedtijd,
        }

    def herinneringen(self, nu: datetime) -> list[tuple[str, str]]:
        """Meldingen die nu verstuurd moeten worden (elk maximaal één keer per dag)."""
        self.ververs(nu)
        if not self.inst.herinneringen or self.ctx is None or self.voorspelling is None:
            return []
        uit = []
        for a in adviezen(self.ctx, nu.date()):
            if a.onderwerp in HERINNER_ONDERWERPEN and a.tijd and a.tijd <= nu < a.tijd + VENSTER:
                sleutel = "advies:" + a.onderwerp
                if sleutel not in self._verstuurd:
                    self._verstuurd.add(sleutel)
                    uit.append((a.onderwerp, a.tekst.split(". ")[0] + "."))
        stop = self.voorspelling.bedtijd - timedelta(hours=8)
        if stop <= nu < stop + VENSTER and "koffie" not in self._verstuurd:
            self._verstuurd.add("koffie")
            uit.append(("Laatste koffie", "Vanaf nu liever geen cafeïne meer: dat kost je anders slaap vannacht."))
        fase = self.voorspelling.fase_op(nu)
        if fase and fase.naam in HERINNER_FASEN and fase.van <= nu < fase.van + VENSTER:
            sleutel = "fase:" + fase.naam
            if sleutel not in self._verstuurd:
                self._verstuurd.add(sleutel)
                uit.append((fase.naam.capitalize(), HERINNER_FASEN[fase.naam] + f" (tot ~{fase.tot:%H:%M})"))
        return uit
