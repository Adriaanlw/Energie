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
from .slaap import Episode, hoofdslaap_per_dag, laad_dagtotalen, laad_slaap, midslaap_uren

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
        if inst.agenda == "helder":
            from .helder import HelderKoppeling, naar_verplichtingen

            if not (inst.helder_url and inst.helder_sleutel):
                return [], "Helder is nog niet gekoppeld (dashboard > Agenda)."
            koppeling = HelderKoppeling(inst.helder_url, inst.helder_sleutel, cfg.data_map())
            return naar_verplichtingen(
                koppeling.afspraken(), inst.tz, van, tot, inst.helder_spaces, inst.agenda_negeer,
                inst.helder_spaces_uit,
            ), None
        if inst.agenda == "mac":
            if not inst.agenda_kalenders:
                # Nooit stilzwijgend álle agenda's (bijv. de diensten van iemand anders).
                return [], "Apple Agenda: er zijn nog geen agenda's gekozen, dus er wordt niets gebruikt."
            return laad_mac_agenda(inst.tz, van, tot, inst.agenda_kalenders, inst.agenda_negeer), None
        return laad_ics(inst.agenda, inst.tz, van, tot, inst.agenda_negeer), None
    except Exception as e:  # agenda mag nooit de rest blokkeren
        return [], f"Agenda kon niet worden gelezen: {e}"


def bouw_context(inst: cfg.Instellingen, map_: Path, vandaag: Optional[date] = None) -> Context:
    vandaag = vandaag or datetime.now(inst.tz).date()
    bron = _slaapbron(inst, map_)
    episodes = laad_slaap(bron, inst.tz) if bron.exists() else []
    from .dagboek import lees_dutjes

    dutjes = lees_dutjes(map_, inst.tz)
    if dutjes:  # zelf opgegeven dutjes (Apple Watch meet ze meestal niet); overlap met gemeten slaap telt niet dubbel
        episodes = sorted(
            episodes + [d for d in dutjes if not any(e.start < d.eind and d.start < e.eind for e in episodes)],
            key=lambda e: e.start,
        )
    totalen = laad_dagtotalen(bron, inst.tz) if bron.exists() else {}

    verpl, fout = _laad_agenda(inst, vandaag - timedelta(days=AGENDA_TERUG_DAGEN), vandaag + timedelta(days=PLAN_DAGEN))
    eerste = eerste_per_dag(verpl)
    vrije_data = None
    if inst.agenda and fout is None:
        vrije_data = {
            vandaag - timedelta(days=i) for i in range(1, AGENDA_TERUG_DAGEN + 1)
        } - set(eerste)
    if inst.wekker_op_vrije_dagen:
        # Ook op vrije dagen een wekker: alleen echte vakanties (3+ vrije dagen op rij) laten je klok zien.
        alle = vrije_data if vrije_data is not None else {
            vandaag - timedelta(days=i) for i in range(1, AGENDA_TERUG_DAGEN + 1)
            if (vandaag - timedelta(days=i)).weekday() in inst.vrije_dagen
        }
        vrije_data = {d for d in alle if sum(1 for k in range(-2, 3) if d + timedelta(days=k) in alle) >= 3}
    ct = bepaal_chronotype(episodes, tuple(inst.vrije_dagen), vrije_data=vrije_data)
    klok = schat_klokstand(episodes)

    if inst.slaapbehoefte_u:
        behoefte, bron_tekst = inst.slaapbehoefte_u, "ingesteld"
    else:
        behoefte, bron_tekst = schat_slaapbehoefte(episodes, vrije_data, tuple(inst.vrije_dagen))

    if inst.wektijd:
        natuurlijk = cfg.uur_uit_tekst(inst.wektijd)
    else:
        natuurlijk = natuurlijke_wektijd(ct.msfsc if ct else None, behoefte, klok.wakker)
    verplicht = {d: v for d, v in eerste.items() if d >= vandaag}
    if not inst.agenda and not inst.wektijd:
        # Zonder agenda weten we niet wanneer je op moet. Neem aan dat werkdagen
        # (geen vrije dag) gaan zoals je gewend bent, in plaats van ze als vrij te plannen.
        werk_wek = gewone_werkdag_wektijd(episodes, tuple(inst.vrije_dagen))
        if werk_wek is not None:
            for i in range(PLAN_DAGEN):
                d = vandaag + timedelta(days=i)
                if d.weekday() not in inst.vrije_dagen and d not in verplicht:
                    start = datetime(d.year, d.month, d.day, tzinfo=inst.tz) + timedelta(
                        hours=werk_wek, minutes=inst.voorbereiding_min
                    )
                    verplicht[d] = Verplichting(start, "werkdag")
    plan = maak_wekplan(
        vandaag,
        PLAN_DAGEN,
        natuurlijk,
        verplicht,
        inst.voorbereiding_min,
        behoefte,
        inst.inslaaptijd_min,
        huidige_wektijd=klok.wakker if klok.nachten else None,
        uiterlijk=gezonde_laatste_wektijd(
            vandaag, PLAN_DAGEN, inst, gewone_werkdag_wektijd(episodes, tuple(inst.vrije_dagen))
        ),
    )
    return Context(inst, map_, episodes, totalen, verpl, fout, ct, klok, behoefte, bron_tekst, plan)


def schat_slaapbehoefte(
    episodes: list[Episode], vrije_data: Optional[set[date]], vrije_dagen: tuple[int, ...]
) -> tuple[float, str]:
    """Slaapbehoefte: standaard 8 uur (aanbeveling voor volwassenen: 7-9 uur).

    Wat je gewoonlijk slaapt is níet je behoefte (dan zou chronisch te kort slapen
    nooit zichtbaar worden). Wel goed: hoeveel je slaapt als je meerdere vrije dagen
    achter elkaar hebt (vakantie). Na de eerste 1-2 nachten is de inhaalslaap dan
    voorbij en zie je je echte behoefte (Kitamura e.a. 2016).
    """
    per_dag = {d: e for d, e in hoofdslaap_per_dag(episodes).items() if not e.aangevuld}

    def vrij(d: date) -> bool:
        return d in vrije_data if vrije_data is not None else d.weekday() in vrije_dagen

    duren = []
    reeks: list[date] = []
    for d in sorted(per_dag):
        if vrij(d) and (not reeks or (d - reeks[-1]).days == 1):
            reeks.append(d)
        else:
            reeks = [d] if vrij(d) else []
        if len(reeks) >= 3:  # derde (en latere) vrije nacht op rij
            duren.append(per_dag[d].duur_u)
    if len(duren) >= 3:
        from statistics import median

        return max(7.0, min(9.0, median(duren))), f"geleerd uit {len(duren)} nachten in vrije periodes"
    return 8.0, "standaard (aanbeveling 7-9 uur; wordt geleerd in je vakanties)"


# Hoe laat je op vrije dagen hooguit opstaat, ook als je klok later wil:
LICHT_NA_ZONSOPGANG_U = 1.5  # wakker binnen ~1,5 uur na zonsopkomst: dan krijg je nog ochtendlicht
VRIJ_NA_WERKDAG_U = 2.0  # sociale jetlag klein houden (Wittmann e.a. 2006; Roenneberg e.a. 2012)


def gezonde_laatste_wektijd(
    vandaag: date, dagen: int, inst, werk_wek: Optional[float]
) -> dict[date, tuple[float, str]]:
    """Per dag de laatste gezonde wektijd.

    * Ochtendlicht is het sterkste signaal dat je klok op tijd houdt. Sta je ver na
      zonsopkomst op (in de Groningse winter komt de zon pas rond 08:45 op en is het om
      16:15 alweer donker), dan mis je het en schuift je klok steeds later.
    * Een groot verschil tussen werk- en vrije dagen (sociale jetlag) geeft elke maandag
      een kleine jetlag; houd het binnen ~2 uur.
    """
    from .zon import zon

    uit: dict[date, tuple[float, str]] = {}
    for i in range(dagen):
        d = vandaag + timedelta(days=i)
        kandidaten = []
        z = zon(d, inst.breedte, inst.lengte, inst.tz)
        if z.opkomst is not None:
            op = z.opkomst.hour + z.opkomst.minute / 60
            # Pas zinvol als daglicht schaars is: in de zomer is er na 10:00 nog licht genoeg.
            kandidaten.append((max(op + LICHT_NA_ZONSOPGANG_U, 10.0),
                               f"niet later: de zon komt om {z.opkomst:%H:%M} op en ochtendlicht houdt je klok op tijd"))
        if werk_wek is not None:
            kandidaten.append((werk_wek + VRIJ_NA_WERKDAG_U,
                               "niet later: hooguit 2 uur na je werkdagen, anders voelt maandag als een jetlag"))
        if kandidaten:
            uit[d] = min(kandidaten)
    return uit


def gewone_werkdag_wektijd(episodes: list[Episode], vrije_dagen: tuple[int, ...]) -> Optional[float]:
    """Mediaan van je wektijd op werkdagen (laatste 4 weken), of None."""
    from statistics import median

    tijden = [
        midslaap_uren(e) + e.duur_u / 2
        for d, e in sorted(hoofdslaap_per_dag(episodes).items())[-28:]
        if not e.aangevuld and d.weekday() not in vrije_dagen
    ]
    return median(tijden) if len(tijden) >= 3 else None


def _bedtijd_na(ctx: Context, d: date) -> Optional[float]:
    """Geplande lichten-uit voor de nacht na dag d, in uren na middernacht van d+1."""
    morgen = ctx.plan_voor(d + timedelta(days=1))
    return morgen.bedtijd if morgen else None


def dagvoorspelling(ctx: Context, d: date) -> Dagvoorspelling:
    return voorspel_dag(
        ctx.episodes, d, ctx.inst.tz, ctx.params, ctx.inst.kalibratie_obj, bedtijd_uren=_bedtijd_na(ctx, d)
    )


def kies_actieve(voorspelling_voor, nu: datetime) -> Dagvoorspelling:
    """De voorspelling die nu geldt: de laatste 'dag' waarvan je wektijd al voorbij is.

    Na middernacht maar voor je wektijd is het nog 'gisteren'. Wie overdag slaapt
    (bijv. 11:00-19:00) kan 's avonds al op de dag van morgen zitten.
    """
    for d in (nu.date() + timedelta(days=1), nu.date(), nu.date() - timedelta(days=1)):
        v = voorspelling_voor(d)
        if v.wakker <= nu:
            return v
    return voorspelling_voor(nu.date() - timedelta(days=1))


def huidige_voorspelling(ctx: Context, nu: datetime) -> Dagvoorspelling:
    return kies_actieve(lambda d: dagvoorspelling(ctx, d), nu)


def adviezen(ctx: Context, d: date) -> list[Advies]:
    plan = ctx.plan_voor(d)
    try:
        dip = dagvoorspelling(ctx, d).dip
    except Exception:
        dip = None
    bed_u = _bedtijd_na(ctx, d)
    bed = None
    if bed_u is not None:
        morgen = d + timedelta(days=1)
        bed = datetime(morgen.year, morgen.month, morgen.day, tzinfo=ctx.inst.tz) + timedelta(hours=bed_u)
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
        bedtijd=bed,
    )


# ---------------------------------------------------------------------------
HERINNER_ONDERWERPEN = {"Daglichtlamp", "Ochtendlicht", "Licht dimmen", "Naar bed"}
HERINNER_FASEN = {
    "ochtendpiek": "Je ochtendpiek begint: goed moment voor je moeilijkste werk.",
    "piek": "Je piek begint: goed moment voor je moeilijkste werk.",
    "middagdip": "Middagdip: routinewerk, even naar buiten, of een dutje als je wilt.",
    "tweede piek": "Tweede piek: weer een goede periode voor geconcentreerd of creatief werk.",
}
VENSTER = timedelta(minutes=20)
VERVERS_ELKE = timedelta(minutes=30)
FOUT_WACHT = timedelta(minutes=10)


def _bron_versie(inst: cfg.Instellingen, map_: Path) -> tuple:
    """Verandert als er nieuwe gegevens zijn (wijzigingstijden van de bestanden)."""
    bron = _slaapbron(inst, map_)
    if not bron.exists():
        return ()
    if bron.is_file():
        return ((str(bron), bron.stat().st_mtime),)
    return tuple(sorted((str(p), p.stat().st_mtime) for p in bron.rglob("*") if p.is_file()))


class Planner:
    """Houdt de context vers (in een eigen thread) en levert status + herinneringen."""

    def __init__(self, map_: Optional[Path] = None):
        import threading

        self.map = map_ or cfg.data_map()
        self.inst = cfg.laad(self.map)
        self.ctx: Optional[Context] = None
        # (context, voorspellingen) als één geheel: verversen vervangt beide in één keer.
        self._cache: tuple[Optional[Context], dict[date, Dagvoorspelling]] = (None, {})
        self._fout_tot = datetime.min
        self._verstuurd: set[str] = set()
        self._verstuurd_dag: Optional[date] = None
        self._bezig = threading.Lock()
        self._laatste_poging = datetime.min
        self._versie: tuple = ()
        self._instellingen_mtime = 0.0
        self._ctx_dag: Optional[date] = None

    # -- verversen -----------------------------------------------------------
    def _moet_verversen(self, nu: datetime) -> bool:
        if datetime.now() < self._fout_tot or datetime.now() - self._laatste_poging < timedelta(minutes=1):
            return False
        if self.ctx is None or self._ctx_dag != nu.date():
            return True
        pad = cfg.pad(self.map)
        if pad.exists() and pad.stat().st_mtime != self._instellingen_mtime:
            return True
        return datetime.now() - self.ctx.gemaakt > VERVERS_ELKE

    def _ververs_nu(self, nu: datetime) -> None:
        try:
            pad = cfg.pad(self.map)
            self._instellingen_mtime = pad.stat().st_mtime if pad.exists() else 0.0
            self.inst = cfg.laad(self.map)
            # Versie = slaapbestanden + instellingen: verandert een van beide, dan opnieuw opbouwen.
            versie = (_bron_versie(self.inst, self.map), self._instellingen_mtime)
            if self.ctx is not None and versie == self._versie and self._ctx_dag == nu.date() and not (
                datetime.now() - self.ctx.gemaakt > timedelta(hours=6)
            ):
                self.ctx.gemaakt = datetime.now()  # niets nieuws
                return
            ctx = bouw_context(self.inst, self.map, nu.date())
            self._cache = (ctx, {})
            self.ctx = ctx
            self._versie = versie
            self._ctx_dag = nu.date()
        except Exception as e:  # nooit de dienst laten vallen op slechte gegevens
            print(f"Planner kon niet verversen: {e}", file=sys.stderr)
            self._fout_tot = datetime.now() + FOUT_WACHT  # niet elke minuut opnieuw proberen

    def ververs(self, nu: datetime, wacht: bool = False) -> None:
        """Start een verversing op de achtergrond (of wacht erop met wacht=True)."""
        import threading

        if not self._moet_verversen(nu) or not self._bezig.acquire(blocking=False):
            return
        self._laatste_poging = datetime.now()

        def werk():
            try:
                self._ververs_nu(nu)
            finally:
                self._bezig.release()

        if wacht:
            werk()
        else:
            threading.Thread(target=werk, daemon=True).start()

    def _voorspelling(self, nu: datetime) -> Optional[Dagvoorspelling]:
        ctx, cache = self._cache
        if ctx is None:
            return None
        return kies_actieve(lambda d: cache[d] if d in cache else cache.setdefault(d, dagvoorspelling(ctx, d)), nu)

    # -- status --------------------------------------------------------------
    def status(self, nu: datetime, gemeten: list[tuple[datetime, float]], gemeten_nu: Optional[float]) -> dict:
        from .kalibratie import lees_zelfinschattingen

        self.ververs(nu)
        try:
            v = self._voorspelling(nu)
        except Exception as e:
            v = None
            print(f"Voorspelling mislukt: {e}", file=sys.stderr)
        if v is None:
            if gemeten_nu is None:
                return {"kss": None}
            return {"kss": round(gemeten_nu, 1), "niveau": kss_niveau(gemeten_nu), "bron": "camera"}
        zelf = lees_zelfinschattingen(self.map, self.inst.tz)
        corr = live_correctie(gemeten, v.curve.kss_op, nu, zelf) or 0.0
        n = analyse_nu(v, nu, corr)
        kss = gemeten_nu if (gemeten_nu is not None and gemeten_nu >= 5.5) else n.kss
        bron = "camera" if kss == gemeten_nu else "voorspelling" + (" + camera" if gemeten_nu is not None else "")
        return {
            "kss": round(kss, 1),
            "niveau": kss_niveau(kss),
            "bron": bron,
            "kss_voorspeld": round(n.kss, 1),
            "fase": n.fase.naam if n.fase else None,
            "fase_tot": n.fase.tot if n.fase else None,
            "fase_uitleg": n.fase.uitleg if n.fase else None,
            "alert_tot": n.alert_tot,
            "slaperig_vanaf": n.slaperig_vanaf,
            "correctie": corr,
            "bedtijd": v.bedtijd,
            "slaapt_volgens_planning": nu >= v.bedtijd,
        }

    def herinneringen(self, nu: datetime) -> list[tuple[str, str]]:
        """Meldingen die nu verstuurd moeten worden (elk maximaal één keer per dag)."""
        self.ververs(nu)
        try:
            v = self._voorspelling(nu)
        except Exception:
            return []
        if not self.inst.herinneringen or self.ctx is None or v is None:
            return []
        if self._verstuurd_dag != v.datum:
            self._verstuurd.clear()
            self._verstuurd_dag = v.datum
        uit = []
        for a in adviezen(self.ctx, v.datum):
            if a.onderwerp in HERINNER_ONDERWERPEN and a.tijd and a.tijd <= nu < a.tijd + VENSTER:
                sleutel = "advies:" + a.onderwerp
                if sleutel not in self._verstuurd:
                    self._verstuurd.add(sleutel)
                    uit.append((a.onderwerp, a.tekst.split(". ")[0] + "."))
        stop = v.bedtijd - timedelta(hours=8)
        if stop <= nu < stop + VENSTER and "koffie" not in self._verstuurd:
            self._verstuurd.add("koffie")
            uit.append(("Laatste koffie", "Vanaf nu liever geen cafeïne meer: dat kost je anders slaap vannacht."))
        fase = v.fase_op(nu)
        if fase and fase.naam in HERINNER_FASEN and fase.van <= nu < fase.van + VENSTER:
            sleutel = "fase:" + fase.naam
            if sleutel not in self._verstuurd:
                self._verstuurd.add(sleutel)
                uit.append((fase.naam.capitalize(), HERINNER_FASEN[fase.naam] + f" (tot ~{fase.tot:%H:%M})"))
        return uit
