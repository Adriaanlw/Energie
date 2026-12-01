"""Verplichtingen uit je agenda halen, zodat de planner weet hoe laat je op moet.

Twee manieren:
  * Een iCal-link of .ics-bestand (Apple Agenda: deel een agenda of exporteer;
    Google Agenda: "Geheim adres in iCal-indeling"). Werkt op elk systeem.
  * Direct uit Apple Agenda op je Mac (via EventKit). Daarvoor vraagt macOS
    één keer toestemming. Vereist het pakket pyobjc-framework-EventKit.

Hele-dag-afspraken (verjaardagen, "vakantie") tellen niet als verplichting.
"""

from __future__ import annotations

import re
import sys
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from pathlib import Path
from typing import Iterable, Optional


@dataclass(frozen=True)
class Verplichting:
    start: datetime
    titel: str


def _naar_datetime(waarde, tz: tzinfo) -> Optional[datetime]:
    if isinstance(waarde, datetime):
        return waarde.replace(tzinfo=tz) if waarde.tzinfo is None else waarde.astimezone(tz)
    return None  # een date = hele-dag-afspraak


def lees_ics(tekst: str, tz: tzinfo, van: date, tot: date, negeer: Iterable[str] = ()) -> list[Verplichting]:
    import icalendar
    import recurring_ical_events

    kal = icalendar.Calendar.from_ical(tekst)
    begin = datetime.combine(van, time(0), tz)
    eind = datetime.combine(tot + timedelta(days=1), time(0), tz)
    patronen = [re.compile(p, re.IGNORECASE) for p in negeer]
    uit = []
    for ev in recurring_ical_events.of(kal).between(begin, eind):
        if str(ev.get("TRANSP", "")).upper() == "TRANSPARENT":
            continue  # "vrij" gemarkeerd
        if str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start = _naar_datetime(ev.decoded("DTSTART"), tz)
        if start is None:
            continue
        titel = str(ev.get("SUMMARY", ""))
        if any(p.search(titel) for p in patronen):
            continue
        uit.append(Verplichting(start, titel))
    return sorted(uit, key=lambda v: v.start)


def laad_ics(bron: str, tz: tzinfo, van: date, tot: date, negeer: Iterable[str] = ()) -> list[Verplichting]:
    if re.match(r"^(https?|webcal)://", bron):
        import ssl

        try:  # python.org-Python op de Mac heeft zonder certifi geen certificaten
            import certifi

            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            context = ssl.create_default_context()
        url = re.sub(r"^webcal://", "https://", bron)
        with urllib.request.urlopen(url, timeout=20, context=context) as r:  # noqa: S310 - door gebruiker ingesteld
            tekst = r.read().decode("utf-8", "replace")
    else:
        tekst = Path(bron).expanduser().read_text(encoding="utf-8", errors="replace")
    return lees_ics(tekst, tz, van, tot, negeer)


def agenda_toegang(vragen: bool = False, wacht_s: float = 60) -> Optional[bool]:
    """True/False = wel/geen toegang tot Apple Agenda; None = kan niet (geen Mac/pyobjc).

    Met `vragen=True` toont macOS (één keer) de toestemmingsvraag. Roep dat aan vanuit
    het menu (hoofdthread), niet stilletjes op de achtergrond.
    """
    if sys.platform != "darwin":
        return None
    try:
        import threading

        import EventKit  # type: ignore
    except ImportError:
        return None
    status = EventKit.EKEventStore.authorizationStatusForEntityType_(EventKit.EKEntityTypeEvent)
    # 3 = volledige toegang (vroeger 'authorized'); 4 = alleen schrijven (macOS 14+, niet genoeg);
    # 2 = geweigerd; 1 = beperkt; 0 = nog niet gevraagd
    if status == 3:
        return True
    if status != 0 or not vragen:
        return False
    store = EventKit.EKEventStore.alloc().init()
    klaar = threading.Event()
    toegang = {"ok": False}

    def antwoord(ok, _fout):
        toegang["ok"] = bool(ok)
        klaar.set()

    if hasattr(store, "requestFullAccessToEventsWithCompletion_"):  # macOS 14+
        store.requestFullAccessToEventsWithCompletion_(antwoord)
    else:
        store.requestAccessToEntityType_completion_(EventKit.EKEntityTypeEvent, antwoord)
    klaar.wait(wacht_s)
    if not klaar.is_set():  # nog geen antwoord: kijk naar de status zoals die nu is
        return EventKit.EKEventStore.authorizationStatusForEntityType_(EventKit.EKEntityTypeEvent) == 3
    return toegang["ok"]


def laad_mac_agenda(
    tz: tzinfo, van: date, tot: date, kalenders: Iterable[str] = (), negeer: Iterable[str] = ()
) -> list[Verplichting]:
    """Leest Apple Agenda via EventKit (alleen macOS). Vraagt zelf geen toestemming:
    dat gebeurt via het menu 'Agenda koppelen'. Zonder toegang: lege lijst."""
    if agenda_toegang(vragen=False) is not True:
        raise RuntimeError("geen toegang tot Apple Agenda (kies 'Agenda koppelen' in het menu)")
    import EventKit  # type: ignore
    from Foundation import NSDate  # type: ignore

    store = EventKit.EKEventStore.alloc().init()

    namen = set(kalenders)
    if not namen:
        return []  # nooit alle agenda's: alleen wat je zelf hebt aangevinkt
    gekozen = [k for k in store.calendarsForEntityType_(EventKit.EKEntityTypeEvent) if k.title() in namen]
    if not gekozen:
        return []
    begin = datetime.combine(van, time(0), tz)
    eind = datetime.combine(tot + timedelta(days=1), time(0), tz)
    pred = store.predicateForEventsWithStartDate_endDate_calendars_(
        NSDate.dateWithTimeIntervalSince1970_(begin.timestamp()),
        NSDate.dateWithTimeIntervalSince1970_(eind.timestamp()),
        gekozen,
    )
    patronen = [re.compile(p, re.IGNORECASE) for p in negeer]
    uit = []
    for ev in store.eventsMatchingPredicate_(pred) or []:
        if ev.isAllDay() or ev.availability() == EventKit.EKEventAvailabilityFree:
            continue
        if ev.status() == getattr(EventKit, "EKEventStatusCanceled", 3):
            continue
        titel = str(ev.title() or "")
        if any(p.search(titel) for p in patronen):
            continue
        start = datetime.fromtimestamp(ev.startDate().timeIntervalSince1970(), tz)
        uit.append(Verplichting(start, titel))
    return sorted(uit, key=lambda v: v.start)


def mac_agendanamen() -> list[str]:
    """Namen van je agenda's in Apple Agenda (om te kiezen welke meetellen)."""
    if agenda_toegang(vragen=False) is not True:
        return []
    import EventKit  # type: ignore

    store = EventKit.EKEventStore.alloc().init()
    return sorted({str(k.title()) for k in store.calendarsForEntityType_(EventKit.EKEntityTypeEvent)})


def eerste_per_dag(verplichtingen: list[Verplichting], tot_uur: int = 14) -> dict[date, Verplichting]:
    """De eerste verplichting per dag die vóór `tot_uur` begint (bepaalt je wektijd)."""
    uit: dict[date, Verplichting] = {}
    for v in verplichtingen:
        if v.start.hour >= tot_uur:
            continue
        d = v.start.date()
        if d not in uit or v.start < uit[d].start:
            uit[d] = v
    return uit
