"""Opdrachtregel: `energieplanner [vandaag|nu|planning|advies|dagen|chronotype|reis|scenario|kalibreer|instellen]`."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo, available_timezones

from . import config as cfg
from .advies import scenario_eerder_op, scenario_later_naar_bed
from .chronotype import tijd_tekst
from .dag import Dagvoorspelling, analyse_nu
from .dagen import beste_slaapduur, dagoverzicht, herstel_advies, slaapschuld, verbanden
from .dienst import PLAN_DAGEN as PLAN_MAX
from .dienst import Context, adviezen, bouw_context, dagvoorspelling, huidige_voorspelling
from .kalibratie import (
    kalibreer,
    lees_monitor,
    lees_zelfinschattingen,
    live_correctie,
    voeg_zelfinschatting_toe,
)
from .model import KSS_OMSCHRIJVING
from .reis import maak_reisplan
from .zon import zon

DAGNAMEN = ["ma", "di", "wo", "do", "vr", "za", "zo"]


def _monitor_map(inst: cfg.Instellingen) -> Path:
    if inst.monitor_logboek:
        return Path(inst.monitor_logboek).expanduser()
    from vermoeidheidsmonitor.paden import data_map, logboek_map

    return logboek_map(data_map())


def _uu(t: Optional[datetime]) -> str:
    return "--:--" if t is None else f"{t:%H:%M}"


def _duur(td: timedelta) -> str:
    m = max(0, int(td.total_seconds() // 60))
    return f"{m // 60} u {m % 60:02d} min" if m >= 60 else f"{m} min"


def _waarschuwingen(ctx: Context) -> None:
    if not ctx.episodes:
        print("Let op: nog geen slaapgegevens gevonden; ik reken met je ingestelde of standaardtijden.")
        print("        Zie 'energieplanner instellen --slaapbron ...'.\n")
    if ctx.agenda_fout:
        print(f"Let op: {ctx.agenda_fout}\n")


def grafiek(v: Dagvoorspelling, nu: Optional[datetime] = None, breedte: int = 64) -> str:
    """Alertheid in tekst: hoe hoger de balk, hoe alerter (10 - KSS)."""
    van, tot = v.wakker, v.bedtijd + timedelta(hours=1)
    stap = (tot - van) / breedte
    kss = [v.curve.kss_op(van + i * stap) for i in range(breedte)]
    labels = {9: "zeer alert ", 7: "alert      ", 5: "neutraal   ", 3: "slaperig   ", 1: "z.slaperig "}
    regels = []
    for niveau in range(9, 0, -1):
        rij = "".join("█" if 10 - k >= niveau - 0.5 else " " for k in kss)
        regels.append(f"{labels.get(niveau, ' ' * 11)}│{rij}")
    regels.append("           └" + "".join("┼" if i % 8 == 0 else "─" for i in range(breedte)))
    regels.append("            " + "".join(f"{(van + i * stap):%H:%M}".ljust(8) for i in range(0, breedte, 8)))
    if nu and van <= nu <= tot:
        regels.append("            " + " " * int((nu - van) / stap) + "▲ nu")
    return "\n".join(regels)


def _nu(args, tz) -> datetime:
    if getattr(args, "tijd", None):
        d = args.datum or datetime.now(tz).date()
        return datetime.combine(d, args.tijd, tz)
    return datetime.now(tz)


def _tijd_arg(s: str):
    try:
        return datetime.strptime(s.strip(), "%H:%M").time()
    except ValueError:
        raise argparse.ArgumentTypeError(f"ongeldige tijd '{s}', gebruik UU:MM, bijv. 14:30") from None


def _tussen(laag, hoog, soort=int):
    def lees(s: str):
        try:
            x = soort(s)
        except ValueError:
            raise argparse.ArgumentTypeError(f"'{s}' is geen getal") from None
        if not laag <= x <= hoog:
            raise argparse.ArgumentTypeError(f"kies een waarde tussen {laag} en {hoog}")
        return x

    return lees


def _datum_arg(s: str) -> date:
    try:
        return date.fromisoformat(s.strip())
    except ValueError:
        raise argparse.ArgumentTypeError(f"ongeldige datum '{s}', gebruik JJJJ-MM-DD, bijv. 2027-03-01") from None


# ---------------------------------------------------------------------------
def opdracht_vandaag(ctx: Context, args, alleen_nu: bool = False) -> int:
    inst = ctx.inst
    nu = _nu(args, inst.tz)
    if args.datum and not args.tijd:
        v = dagvoorspelling(ctx, args.datum)
    else:
        v = huidige_voorspelling(ctx, nu)  # na middernacht nog 'gisteren'
    dag = v.datum
    metingen = lees_monitor(_monitor_map(inst), inst.tz, vanaf=dag)
    zelf = lees_zelfinschattingen(ctx.map, inst.tz)
    live = nu >= v.wakker
    corr = live_correctie(metingen, v.curve.kss_op, nu, zelf) if live else None
    n = analyse_nu(v, nu, corr or 0.0)
    _waarschuwingen(ctx)

    if live:
        k = int(round(n.kss))
        if nu > v.bedtijd:
            print(f"Het is na je bedtijd ({v.bedtijd:%H:%M}). Ben je nog niet gaan slapen, dan ben je nu "
                  f"{n.niveau} (KSS ~{n.kss:.1f}: {KSS_OMSCHRIJVING[k]}).")
        else:
            print(f"Nu ({nu:%H:%M}): {n.niveau}, KSS ~{n.kss:.1f} ({KSS_OMSCHRIJVING[k]})")
        if n.fase:
            print(f"Fase: {n.fase.naam} (nog {_duur(n.fase_resterend)}, tot {n.fase.tot:%H:%M})")
            print(f"      {n.fase.uitleg}")
        if n.alert_vanaf:
            print(f"Je bent net wakker; alert vanaf ongeveer {n.alert_vanaf:%H:%M}.")
        elif n.alert_tot:
            verw, vroeg, laat = n.alert_tot
            print(f"Alert tot ongeveer {verw:%H:%M}  (tussen {vroeg:%H:%M} en {laat:%H:%M})")
        elif n.kss < 5 and nu < v.bedtijd:
            print(f"Alert tot je bedtijd (~{v.bedtijd:%H:%M}).")
        if n.kss >= 7:
            print("Let op: je reactievermogen is nu merkbaar verminderd; extra voorzichtig in het verkeer, "
                  "en geen belangrijke beslissingen als het kan wachten.")
        if n.slaperig_vanaf:
            verw, vroeg, laat = n.slaperig_vanaf
            print(f"Erg slaperig vanaf ongeveer {verw:%H:%M}  (tussen {vroeg:%H:%M} en {laat:%H:%M})")
        if corr:
            richting = "slaperiger" if corr > 0 else "alerter"
            print(f"Je bent nu {richting} dan voorspeld ({corr:+.1f} KSS, gemeten of zelf aangegeven); "
                  "de voorspelling is daarop aangepast.")
        if nu > v.bedtijd:
            print("Dim het licht en ga slapen. (Al geslapen en vroeg wakker? Dan geldt dit niet; je slaap van "
                  "vannacht wordt meegenomen zodra je horloge hem heeft doorgegeven.)")
        else:
            print("Tussendoor kun je elke 1 à 2 uur een kort dipje voelen; dat is normaal en niet te voorspellen.")
    if alleen_nu:
        return 0

    schuld, nachten = slaapschuld(ctx.episodes, ctx.slaapbehoefte_u, dag)
    print(f"\nEnergiecurve {DAGNAMEN[dag.weekday()]} {dag:%d-%m-%Y}")
    print(grafiek(v, nu if dag == nu.date() else None))
    print()
    print(f"Wakker {v.wakker:%H:%M}" + (" (geschat)" if v.wektijd_geschat else "") + f"   bedtijd ~{v.bedtijd:%H:%M}")
    print(f"Ochtendpiek ~{_uu(v.piek)}   middagdip ~{_uu(v.dip)}   tweede piek ~{_uu(v.tweede_piek)}")
    print(f"Tweede wind (moeilijk inslapen) {v.wmz[0]:%H:%M}-{v.wmz[1]:%H:%M}")
    print(f"Zekerheid van de voorspelling: ±{v.klok.onzekerheid_u * 60:.0f} min "
          f"({v.klok.nachten} nachten gemeten; je ritme wisselt ±{v.klok.onregelmatigheid_u * 60:.0f} min)")
    print(herstel_advies(schuld) + (f" ({nachten} nachten gemeten)" if nachten else ""))
    kal = inst.kalibratie_obj
    if kal:
        print(f"Persoonlijk gekalibreerd op {kal.dagen} dagen / {kal.uren:.0f} uur camerameting.")
    print("\nFasen:")
    for f in v.fasen:
        print(f"  {f.van:%H:%M}-{f.tot:%H:%M}  {f.naam}")
    return 0


def opdracht_planning(ctx: Context, args) -> int:
    _waarschuwingen(ctx)
    ct = ctx.chronotype
    print(f"Slaapbehoefte {ctx.slaapbehoefte_u:.1f} uur ({ctx.slaapbehoefte_bron}); "
          f"chronotype {'MSFsc ' + tijd_tekst(ct.msfsc) + ', ' + ct.categorie_5 if ct else 'nog onbekend'}")
    if not ctx.inst.agenda:
        print("Geen agenda gekoppeld: zie 'energieplanner instellen --agenda mac' of een iCal-link.\n")
    print("Datum        Opstaan  Lichten uit  Waarom")
    for p in ctx.wekplan[: args.dagen]:
        print(f"{DAGNAMEN[p.datum.weekday()]} {p.datum:%d-%m}     {tijd_tekst(p.wektijd)}    "
              f"{tijd_tekst(p.bedtijd)}        {p.reden}")
    return 0


def opdracht_advies(ctx: Context, args) -> int:
    inst = ctx.inst
    d = args.datum or datetime.now(inst.tz).date()
    z = zon(d, inst.breedte, inst.lengte, inst.tz)
    _waarschuwingen(ctx)
    print(f"Advies voor {d:%d-%m-%Y} in {inst.plaats}")
    print(f"Zon op {_uu(z.opkomst)}, onder {_uu(z.ondergang)} (daglicht {z.daglengte_u or 0:.1f} uur)")
    print(f"Slaapbehoefte: {ctx.slaapbehoefte_u:.1f} uur ({ctx.slaapbehoefte_bron})")
    gisteren = ctx.totalen.get("daglicht", {}).get(d - timedelta(days=1))
    if gisteren is not None:
        oordeel = "goed" if gisteren >= 60 else "aan de lage kant" if gisteren >= 20 else "weinig"
        print(f"Daglicht gisteren (Apple Watch): {gisteren:.0f} min ({oordeel}; streef naar 1 uur of meer)")
    print()
    for a in adviezen(ctx, d):
        print(f"{_uu(a.tijd)}  {a.onderwerp}  [{a.bewijs}]")
        print(f"       {a.tekst}\n")
    return 0


def opdracht_dagen(ctx: Context, args) -> int:
    inst = ctx.inst
    vandaag = datetime.now(inst.tz).date()
    metingen = lees_monitor(_monitor_map(inst), inst.tz, vanaf=vandaag - timedelta(days=args.dagen))
    rijen = dagoverzicht(ctx.episodes, ctx.totalen, metingen, ctx.slaapbehoefte_u, vandaag, args.dagen)
    try:
        from vermoeidheidsmonitor.pvt import lees_pvt

        per_dag: dict = {}
        for t, u in lees_pvt():
            per_dag.setdefault(t.astimezone(inst.tz).date(), []).append(u["missers"])
        for r in rijen:
            if r.datum in per_dag:
                r.pvt_missers = sum(per_dag[r.datum]) / len(per_dag[r.datum])
    except Exception:
        pass
    print("Dag       Slaap  Bed    Schuld  Daglicht  Sport*  Horloge  KSS (camera)  Reactietest")

    def f(x, fmt, leeg="  -  "):
        return leeg if x is None else format(x, fmt)

    for r in rijen:
        print(f"{DAGNAMEN[r.datum.weekday()]} {r.datum:%d-%m}  {f(r.slaap_u, '4.1f', '  - ')}u  "
              f"{_uu(r.inslapen)}  {f(r.schuld_u, '4.1f', '  - ')}u  {f(r.daglicht_min, '5.0f')}min "
              f"{f(r.sport_min, '4.0f', '  - ')}min  {f(r.draaguren, '3.0f', ' - ')}u     "
              f"{f(r.kss_gemeten, '4.1f', '  - ')}          "
              f"{'-' if r.pvt_missers is None else f'{r.pvt_missers:.0f} missers'}")
    print("* sport van de dag ervoor. '-' = onbekend (horloge niet of maar kort om); telt niet mee.\n")
    vb = verbanden(rijen)
    if not vb:
        print("Nog te weinig dagen met cameragegevens om verbanden te zien (minimaal 10).")
    else:
        print("Samenhang met hoe slaperig je overdag was (geen bewijs van oorzaak):")
        for v in vb:
            print("  " + v.zin)
    b = beste_slaapduur(rijen)
    if b:
        print(f"\nJe was het alertst na nachten van ~{b[0]:.1f} uur slaap (n={b[1]}). "
              "Dat is een aanwijzing voor je slaapbehoefte; stel hem in met --slaapbehoefte.")
    return 0


def opdracht_chronotype(ctx: Context, args) -> int:
    ct = ctx.chronotype
    klok = ctx.klok
    if ct is None:
        print("Nog niet genoeg gegevens: er zijn minstens 2 vrije dagen (zonder wekker) nodig, liefst 4 weken.")
        if not ctx.inst.agenda:
            print("Vrije dagen staan nu op: " + ", ".join(DAGNAMEN[d] for d in ctx.inst.vrije_dagen)
                  + " (koppel je agenda, dan herken ik vrije dagen en vakanties zelf).")
        return 0
    print(f"Chronotype: midden van je slaap op vrije dagen (gecorrigeerd) = {tijd_tekst(ct.msfsc)} (MCTQ: MSFsc)")
    print(f"  {ct.categorie_3}  /  {ct.categorie_5}")
    print(f"  Betrouwbaarheid: {ct.betrouwbaarheid} ({ct.vrije_nachten} vrije en {ct.werknachten} werknachten)")
    print(f"  Midslaap vrije dagen {tijd_tekst(ct.msf)}, werkdagen "
          f"{tijd_tekst(ct.msw) if ct.msw is not None else '-'}")
    regel = f"  Slaapduur vrije dagen {ct.sd_vrij:.1f} u"
    if ct.sd_werk is not None:
        regel += f", werkdagen {ct.sd_werk:.1f} u"
    print(regel)
    if ct.sociale_jetlag is not None:
        oordeel = "klein" if ct.sociale_jetlag < 1 else "merkbaar" if ct.sociale_jetlag < 2 else "groot"
        print(f"  Sociale jetlag: {ct.sociale_jetlag * 60:.0f} min ({oordeel})")
    print(f"\nKlok nu: midslaap ~{tijd_tekst(klok.midslaap)}, gewoonte {tijd_tekst(klok.inslapen)}-"
          f"{tijd_tekst(klok.wakker)}")
    return 0


def _zoek_tijdzone(naam: str) -> ZoneInfo:
    if naam in available_timezones():
        return ZoneInfo(naam)
    sleutel = naam.lower().replace(" ", "_")
    treffers = sorted(z for z in available_timezones() if z.lower().endswith("/" + sleutel))
    if not treffers:
        treffers = sorted(z for z in available_timezones() if sleutel in z.lower())
    if not treffers:
        raise SystemExit(f"Onbekende plaats of tijdzone: {naam}. Gebruik bijv. 'New_York' of 'Asia/Tokyo'.")
    return ZoneInfo(treffers[0])


def opdracht_reis(ctx: Context, args) -> int:
    bestemming = _zoek_tijdzone(args.naar)
    if args.terug and args.terug <= args.vertrek:
        raise SystemExit("De terugreis moet na het vertrek liggen.")
    plan = maak_reisplan(
        ctx.klok, ctx.inst.tz, bestemming, args.vertrek, args.terug, args.voorbereiden, bestemming_naam=args.naar
    )
    _print_reisplan(f"Reis naar {args.naar} ({bestemming.key})", plan)
    if plan.terugreis:
        _print_reisplan("\nTerugreis naar huis", plan.terugreis)
    if plan.dagen:
        print("\nAlgemeen: eet op lokale tijden zodra je er bent, drink genoeg in het vliegtuig, weinig alcohol. "
              "Melatonine kan helpen; overleg dosis en moment met je huisarts.")
    return 0


def _print_reisplan(kop: str, plan) -> None:
    print(f"{kop}: {plan.strategie}")
    print(plan.uitleg + "\n")
    for d in plan.dagen:
        print(f"{DAGNAMEN[d.datum.weekday()]} {d.datum:%d-%m} ({d.plaats}, lokale tijd)")
        print(f"   slapen  {d.bedtijd:%H:%M} - {d.wektijd:%H:%M}")
        if d.zoek_licht:
            print(f"   licht ZOEKEN    {d.zoek_licht[0]:%H:%M}-{d.zoek_licht[1]:%H:%M}")
        if d.vermijd_licht:
            print(f"   licht VERMIJDEN {d.vermijd_licht[0]:%H:%M}-{d.vermijd_licht[1]:%H:%M}")
        for o in d.opmerkingen:
            print(f"   - {o}")


def opdracht_scenario(ctx: Context, args) -> int:
    regels = (
        scenario_later_naar_bed(ctx.klok, args.uren)
        if args.soort == "later"
        else scenario_eerder_op(ctx.klok, args.uren, args.dagen)
    )
    for r in regels:
        print(f"- {r}")
    return 0


def opdracht_kalibreer(ctx: Context, args) -> int:
    inst = ctx.inst
    metingen = lees_monitor(_monitor_map(inst), inst.tz)
    res = kalibreer(ctx.episodes, metingen, inst.tz, ctx.params, lees_zelfinschattingen(ctx.map, inst.tz))
    print(res.melding)
    if res.kalibratie:
        inst.kalibratie = {**res.kalibratie.__dict__, "datum": datetime.now().isoformat(timespec="seconds")}
        cfg.opslaan(inst, ctx.map)
        print("Opgeslagen.")
    return 0


def opdracht_helder(inst: cfg.Instellingen, map_: Path, args) -> int:
    """Helder koppelen (alleen lezen): inlogmail, link uit de mail, herstelsleutel, test."""
    import getpass

    from .helder import HelderKoppeling, naar_verplichtingen, wis_geheimen

    if args.stap == "ontkoppel":
        wis_geheimen(cfg.data_map())
        cfg.wijzig(lambda i: setattr(i, "agenda", None if i.agenda == "helder" else i.agenda), map_)
        print("Helder ontkoppeld; sleutels verwijderd uit de sleutelhanger.")
        return 0
    if args.stap == "mail":
        if not (args.url and args.sleutel and args.email):
            return _fout("geef --url, --sleutel en --email (zoals in Helder > Gegevens > Synchroniseren)")

        def zet(i):
            i.helder_url, i.helder_sleutel, i.helder_email = args.url.rstrip("/"), args.sleutel, args.email

        inst = cfg.wijzig(zet, map_)
        HelderKoppeling(inst.helder_url, inst.helder_sleutel, cfg.data_map()).stuur_inlogmail(inst.helder_email)
        print("Inlogmail verstuurd. Kopieer de link uit de mail (niet aantikken) en geef:")
        print('  energieplanner helder link "<de link>"')
        return 0
    if not (inst.helder_url and inst.helder_sleutel):
        return _fout("eerst: energieplanner helder mail --url ... --sleutel ... --email ...")
    k = HelderKoppeling(inst.helder_url, inst.helder_sleutel, cfg.data_map())
    if args.stap == "link":
        k.bevestig(inst.helder_email or "", args.waarde or input("Link of code uit de mail: "))
        print("Ingelogd. Nu je herstelsleutel: energieplanner helder herstelsleutel")
        return 0
    if args.stap == "herstelsleutel":
        k.zet_herstelsleutel(args.waarde or getpass.getpass("Herstelsleutel (wordt niet getoond of bewaard): "))
        cfg.wijzig(lambda i: setattr(i, "agenda", "helder"), map_)
        print("Gekoppeld. Energie leest voortaan je afspraken uit Helder (alleen lezen).")
    vandaag = datetime.now(inst.tz).date()
    v = naar_verplichtingen(k.afspraken(), inst.tz, vandaag, vandaag + timedelta(days=14), inst.helder_spaces,
                            inst.agenda_negeer)
    print(f"Afspraken met een tijd in de komende 2 weken: {len(v)}")
    for x in v[:8]:
        print(f"  {x.start:%a %d-%m %H:%M}  {x.titel}")
    return 0


def opdracht_voel(inst: cfg.Instellingen, map_: Path, args) -> int:
    from .model import KSS_OMSCHRIJVING

    voeg_zelfinschatting_toe(map_, datetime.now(inst.tz), args.kss)
    print(f"Genoteerd: KSS {args.kss} ({KSS_OMSCHRIJVING[args.kss]}). Dank je; dit maakt de voorspelling persoonlijker.")
    return 0


def _fout(tekst: str) -> int:
    print(f"Fout: {tekst}", file=sys.stderr)
    return 2


def opdracht_instellen(inst: cfg.Instellingen, map_: Path, args) -> int:
    try:
        return _instellen(inst, map_, args)
    except ValueError as e:
        return _fout(str(e))


def _instellen(inst: cfg.Instellingen, map_: Path, args) -> int:
    if args.slaapbron:
        inst.slaapbron = str(Path(args.slaapbron).expanduser())
    if args.agenda:
        inst.agenda = None if args.agenda == "geen" else args.agenda
    if args.kalenders:
        inst.agenda_kalenders = [k.strip() for k in args.kalenders.split(",") if k.strip()]
    if args.voorbereiding is not None:
        if not 0 <= args.voorbereiding <= 240:
            raise ValueError("voorbereidingstijd tussen 0 en 240 minuten")
        inst.voorbereiding_min = args.voorbereiding
    if args.wektijd:
        if args.wektijd == "geen":
            inst.wektijd = None
        else:
            u = cfg.uur_uit_tekst(args.wektijd)
            if not 3 <= u <= 15:
                raise ValueError("een wektijd tussen 03:00 en 15:00, bijv. 07:30")
            inst.wektijd = args.wektijd
    if args.slaapbehoefte is not None:
        if not 4 <= args.slaapbehoefte <= 12:
            raise ValueError("slaapbehoefte moet tussen 4 en 12 uur liggen")
        inst.slaapbehoefte_u = args.slaapbehoefte
    if args.vrije_dagen:
        namen = {"ma": 0, "di": 1, "wo": 2, "do": 3, "vr": 4, "za": 5, "zo": 6,
                 "mo": 0, "tu": 1, "we": 2, "th": 3, "fr": 4, "sa": 5, "su": 6}
        try:
            inst.vrije_dagen = sorted({namen[d.strip()[:2].lower()] for d in args.vrije_dagen.split(",")})
        except KeyError:
            raise ValueError("vrije dagen als bijv. 'za,zo' (ma di wo do vr za zo)") from None
    if args.plaats:
        inst.plaats = args.plaats
    if args.breedte is not None:
        if not -90 <= args.breedte <= 90:
            raise ValueError("breedtegraad tussen -90 en 90")
        inst.breedte = args.breedte
    if args.lengte is not None:
        if not -180 <= args.lengte <= 180:
            raise ValueError("lengtegraad tussen -180 en 180")
        inst.lengte = args.lengte
    if args.tijdzone:
        try:
            inst.tijdzone = _zoek_tijdzone(args.tijdzone).key
        except SystemExit as e:
            raise ValueError(str(e)) from None
    if args.middagdip:
        inst.middagdip = args.middagdip == "aan"
    if args.herinneringen:
        inst.herinneringen = args.herinneringen == "aan"
    pad = cfg.opslaan(inst, map_)
    print(f"Opgeslagen in {pad}")
    for k, v in inst.__dict__.items():
        if k != "kalibratie":
            print(f"  {k}: {v}")
    return 0


# ---------------------------------------------------------------------------
def maak_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="energieplanner", description="Voorspelt je energie over de dag.")
    p.add_argument("--data-map", type=Path, help="eigen map voor instellingen")
    sub = p.add_subparsers(dest="opdracht")

    datum = _datum_arg

    for naam, hulp in (("vandaag", "curve en fasen van vandaag"), ("nu", "waar sta je nu")):
        s = sub.add_parser(naam, help=hulp)
        s.add_argument("--datum", type=datum)
        s.add_argument("--tijd", type=_tijd_arg, help="doe alsof het nu deze tijd is (UU:MM)")
    s = sub.add_parser("planning", help="wektijden voor de komende weken (met je agenda)")
    s.add_argument("--dagen", type=_tussen(1, PLAN_MAX), default=14)
    s = sub.add_parser("advies", help="slaap- en lichtadvies")
    s.add_argument("--datum", type=datum)
    s = sub.add_parser("dagen", help="dagen vergelijken en verbanden zoeken")
    s.add_argument("--dagen", type=_tussen(1, 365), default=28)
    s = sub.add_parser("scenario", help="later naar bed of eerder op")
    s.add_argument("soort", choices=["later", "eerder"])
    s.add_argument("uren", type=_tussen(0.25, 6, float), help="hoeveel uur later/eerder (0,25-6)")
    s.add_argument("--dagen", type=_tussen(1, 30), default=1)
    sub.add_parser("chronotype", help="ben je een ochtend- of avondmens?")
    s = sub.add_parser("reis", help="plan tegen jetlag")
    s.add_argument("--naar", required=True, help="plaats of tijdzone, bijv. New_York of Asia/Tokyo")
    s.add_argument("--vertrek", type=datum, required=True)
    s.add_argument("--terug", type=datum)
    s.add_argument("--voorbereiden", type=_tussen(0, 3), default=2, help="dagen vooraf al schuiven (0-3, standaard 2)")
    sub.add_parser("kalibreer", help="model persoonlijk maken met camera en eigen inschattingen")
    s = sub.add_parser("helder", help="je agenda uit Helder koppelen (alleen lezen)")
    s.add_argument("stap", choices=["mail", "link", "herstelsleutel", "test", "ontkoppel"])
    s.add_argument("waarde", nargs="?", help="de link uit de mail, of je herstelsleutel")
    s.add_argument("--url")
    s.add_argument("--sleutel")
    s.add_argument("--email")
    s = sub.add_parser("voel", help="geef aan hoe slaperig je je nu voelt (KSS 1-9)")
    s.add_argument("kss", type=int, choices=range(1, 10), metavar="KSS",
                   help="1 = extreem alert, 5 = niet alert/niet slaperig, 9 = vecht tegen de slaap")
    s = sub.add_parser("instellen", help="instellingen wijzigen")
    s.add_argument("--slaapbron", help="bestand of map met slaapexport")
    s.add_argument("--agenda", help="'helder', 'mac' (met --kalenders), een iCal-link of .ics-bestand, of 'geen'")
    s.add_argument("--kalenders", help="alleen deze agenda's (komma's), bijv. Werk,Studie")
    s.add_argument("--voorbereiding", type=int, help="minuten tussen opstaan en eerste afspraak")
    s.add_argument("--wektijd", help="vast wekmoment, bijv. 07:00 (of 'geen')")
    s.add_argument("--slaapbehoefte", type=float, help="uren slaap die je nodig hebt")
    s.add_argument("--vrije-dagen", help="bijv. za,zo (alleen zonder agenda)")
    s.add_argument("--plaats")
    s.add_argument("--breedte", type=float)
    s.add_argument("--lengte", type=float)
    s.add_argument("--tijdzone")
    s.add_argument("--middagdip", choices=["aan", "uit"])
    s.add_argument("--herinneringen", choices=["aan", "uit"])
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = maak_parser().parse_args(argv)
    map_ = args.data_map or cfg.data_map()
    inst = cfg.laad(map_)
    opdracht = args.opdracht or "vandaag"
    if opdracht == "instellen":
        return opdracht_instellen(inst, map_, args)
    if opdracht == "voel":
        return opdracht_voel(inst, map_, args)
    if opdracht == "helder":
        try:
            return opdracht_helder(inst, map_, args)
        except (ValueError, RuntimeError) as e:
            return _fout(str(e))
    if not hasattr(args, "datum"):
        args.datum = None
    if not hasattr(args, "tijd"):
        args.tijd = None
    ctx = bouw_context(inst, map_, args.datum or datetime.now(inst.tz).date())
    if opdracht in ("vandaag", "nu"):
        return opdracht_vandaag(ctx, args, alleen_nu=opdracht == "nu")
    return {
        "planning": opdracht_planning,
        "advies": opdracht_advies,
        "dagen": opdracht_dagen,
        "scenario": opdracht_scenario,
        "chronotype": opdracht_chronotype,
        "reis": opdracht_reis,
        "kalibreer": opdracht_kalibreer,
    }[opdracht](ctx, args)


if __name__ == "__main__":
    sys.exit(main())
