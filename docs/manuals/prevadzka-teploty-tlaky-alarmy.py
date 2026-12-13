#!/usr/bin/env python3
"""Prevádzkový prehľad teplôt, tlakov a alarmov. Výstup je PDF vedľa tohto súboru."""

from pathlib import Path

from reportlab.lib.colors import Color, white
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
pdfmetrics.registerFont(TTFont("DejaVu", FONT))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", FONT_BOLD))

NAVY = Color(41 / 255, 71 / 255, 92 / 255)
INK = Color(0.12, 0.14, 0.16)
MUTED = Color(0.28, 0.31, 0.34)
LINE = Color(0.78, 0.80, 0.82)
ROW = Color(0.95, 0.96, 0.96)
OUT = Path(__file__).with_suffix(".pdf")
DATE = "13. december 2026"


def P(text, style):
    return Paragraph(text, style)


def styles():
    base = dict(fontName="DejaVu", textColor=INK)
    return {
        "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=14, leading=17, textColor=INK, spaceAfter=1),
        "lead": ParagraphStyle("lead", fontSize=8.5, leading=11, spaceAfter=6, textColor=MUTED, fontName="DejaVu"),
        "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=11, leading=14, textColor=INK, spaceBefore=7, spaceAfter=2),
        "body": ParagraphStyle("body", fontSize=8.5, leading=11.2, alignment=TA_LEFT, spaceAfter=2, **base),
        "bullet": ParagraphStyle("bullet", fontSize=8.5, leading=11.2, leftIndent=10, bulletIndent=0, spaceAfter=0.5, **base),
        "th": ParagraphStyle("th", fontName="DejaVu-Bold", fontSize=8, leading=10, textColor=white),
        "td": ParagraphStyle("td", fontName="DejaVu", fontSize=7.6, leading=9.6, textColor=INK),
        "tdkey": ParagraphStyle("tdkey", fontName="DejaVu", fontSize=7.4, leading=9.4, textColor=MUTED),
    }


def table(header, rows, widths):
    s = styles()
    kinds = ("td", "tdkey", "td")
    data = [[P(cell, s["th"]) for cell in header]]
    for row in rows:
        data.append([P(cell, s[kinds[i]]) for i, cell in enumerate(row)])
    sheet = Table(data, colWidths=widths, repeatRows=1)
    sheet.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("BACKGROUND", (0, 1), (-1, -1), white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, ROW]),
        ("GRID", (0, 0), (-1, -1), 0.3, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return sheet


def draw_page(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.6)
    canvas.line(16 * mm, height - 14 * mm, width - 16 * mm, height - 14 * mm)
    canvas.setFillColor(INK)
    canvas.setFont("DejaVu", 8)
    canvas.drawString(16 * mm, height - 12 * mm, "Ejector Lozorno")
    canvas.drawRightString(width - 16 * mm, height - 12 * mm, "Teploty, tlaky, alarmy")
    canvas.line(16 * mm, 12 * mm, width - 16 * mm, 12 * mm)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, 7.5 * mm, DATE)
    canvas.drawRightString(width - 16 * mm, 7.5 * mm, str(doc.page))
    canvas.restoreState()


def build():
    s = styles()
    usable = A4[0] - 32 * mm
    story = [
        P("Teploty, tlaky, alarmy a warningy", s["h1"]),
        P("Krátky popis toho, kde sa nastavujú hranice a ako na ne systém reaguje. Cyklus čítania je poll_period_s.", s["lead"]),
        P("Kde sa čo nastavuje", s["h2"]),
        P("Hodnoty sú v YAML pod týmito kľúčmi. Po ich zmene treba reštartovať služby príkazom <b>./restart_all.sh</b>. Skript sám volá sudo. Heslo databázy a pošta sa čítajú pri použití, tie reštart nepotrebujú.", s["body"]),
        table(
            ["Čo", "Súbor a kľúč"],
            [
                ["Ako dlho musia obe teploty držať, kým je štart povolený", "ck_3083es_8ch.yaml<br/>start.hold_s"],
                ["Ako dlho musí teplota ostať mimo vypínacej hranice, kým menič zastaví", "ck_3083es_8ch.yaml<br/>start.stop_hold_s"],
                ["Stred t_gen_in, kanál t3. Štart je ready_min plus ready_hyst, stop pod ready_min mínus ready_hyst.", "channels.t3.ready_min"],
                ["Hysteréza t_gen_in. Pri nule sú obe hrany na ready_min.", "channels.t3.ready_hyst"],
                ["Stred t_cond_in, kanál t6. Štart je pod ready_max mínus ready_hyst, stop nad ready_max plus ready_hyst keď menič nie je stabilný.", "channels.t6.ready_max"],
                ["Stred t_cond_in pri stabilnom INVT. Stop je nad ready_max_stable plus ready_hyst.", "channels.t6.ready_max_stable"],
                ["Hysteréza t_cond_in. Posúva štart aj obe stop hrany.", "channels.t6.ready_hyst"],
                ["Stred t_evap_in, kanál t1. Stop je pod ready_min mínus ready_hyst, obnova nad ready_min plus ready_hyst.", "channels.t1.ready_min"],
                ["Hysteréza t_evap_in. Pásmo medzi hranicami drží posledný stav.", "channels.t1.ready_hyst"],
                ["Prah kavitácie, signál p_gen_prim_from_frq", "invt_gd20.yaml<br/>cavitation.min_kpa"],
                ["Ako dlho musí tlak ostať pod prahom na strope otáčok", "cavitation.confirm_s"],
                ["Strop frekvencie, pri ktorom otáčky už tlak nedorovnajú", "cavitation.frequency_limit_hz"],
                ["Povolený prúd slučky i6, i7 a i8", "common.yaml<br/>alarms.loop_low_ma, loop_high_ma"],
                ["Koľko cyklov bez odpovede je výpadok komunikácie", "common.yaml<br/>alarms.comm_fail_cycles"],
                ["Najvyššia veková hranica vzorky teploty pre štart a polohy ventilu pre STOP pri zatvorenom ventile", "common.yaml<br/>alarms.ready_max_age_s"],
                ["Medzera medzi vzorkami, ktorá ešte nezlomí držanie", "common.yaml<br/>alarms.ready_max_gap_s"],
                ["Najvyššia veková hranica vzorky meniča pri kavitácii", "common.yaml<br/>alarms.cavitation_max_age_s"],
                ["Ako ďaleko do histórie hľadať dosiahnutie cavitation.min_kpa", "common.yaml<br/>alarms.cavitation_arm_lookback_s"],
                ["Nečinnosť, po ktorej sa servis sám zatvorí", "common.yaml<br/>hmi.service_idle_min"],
                ["Prah STOP podľa skutočného otvorenia ventilu. 0 % = úplne zatvorený. na = vypnuté.", "em2rs_556.yaml<br/>valve.closed_stop_percent"],
                ["Príjemcovia alarmového mailu", "emails.yaml<br/>recipients"],
            ],
            [usable * 0.62, usable * 0.38],
        ),
        P("Štart meniča", s["h2"]),
        P("RUN je povolený, až keď naraz platí všetko toto:", s["body"]),
        P("• t_gen_in je aspoň ready_min plus ready_hyst. Táto hrana už stačí.", s["bullet"]),
        P("• t_cond_in je pod ready_max mínus ready_hyst. Hodnota presne na hrane ešte nestačí.", s["bullet"]),
        P("• Obe hranice držia bez prerušenia start.hold_s. t_evap_in bežné RUN neblokuje.", s["bullet"]),
        P("• Posledná vzorka teploty nie je staršia ako ready_max_age_s. Medzera nad ready_max_gap_s čas začína odznova.", s["bullet"]),
        Spacer(1, 2),
        P("Kým to neplatí, bežné tlačidlo RUN je sivé a vypnuté. Na úvodnej karte je NOT READY. Povel sa neuloží na neskôr: keď teploty podmienku splnia, RUN treba stlačiť znova. STOP ide vždy. Park ventilu na valve.park_percent bežné RUN neblokuje; stop od ventilu je až pri valve.closed_stop_percent. Automatický štart nie je „teploty sedia → menič sa sám zapne“; ide len po čakajúcej obnove (na karte AUTO START). Keď je vzorka meniča stará alebo offline, pilulky ukazujú UNKNOWN (nie STOP / NO FAULT) a tlačidlo na Main ostáva STOP, aby sa dal zaradiť stop. RUN ponúkne až čerstvá vzorka so stojacim meničom. Servisný beh tieto teploty obchádza.", s["body"]),
        P("Chýbajúca teplota, hodnota −999 alebo výpadok modulu CK-3083 podmienku nespĺňa.", s["body"]),
        P("HMI – spoločné", s["h2"]),
        P("Vpravo v navigácii je zelený nápis Alt+F4 ends the connection. Na vzdialenom prehliadači (nie na kiosku) tým ukončíte spojenie so stránkou HMI. Platí na všetkých kartách.", s["body"]),
        P("Servisný beh", s["h2"]),
        P("Servis sa otvára na úvodnej karte tlačidlom Service. Heslo je v secrets.yaml, kľúč hmi.service_password. Prázdne heslo znamená, že stačí Open. V menu pribudnú karty zariadení a Close service. Ack na červenej lište je len v servise. Po hmi.service_idle_min bez dotyku sa servis sám zatvorí a obraz sa vráti na hlavnú kartu.", s["body"]),
        P("Kým je servis otvorený, tlačidlo štartu má nápis RUN in service mode. Rovnaký povel je na karte meniča. Tento beh obchádza teplotnú podmienku aj blokovanie od alarmu. Externý stop S4 ostáva: rozopnutý spínač menič nespustí.", s["body"]),
        P("Počas servisného behu nepríde automatický STOP. Studený výparník, studený generátor, horúci kondenzátor, expanzný ventil na 0 %, studená kavitácia ani teplá kavitácia menič nezastavia. Studený výparník, studený generátor a horúci kondenzátor ostanú žltý warning. Teplá kavitácia ostane červený alarm a odíde mail. Žlté warningy ostávajú. Čakajúci štart po teplote aj po ventile sa zruší.", s["body"]),
        P("STOP z karty servisný beh ukončí. Keď sa servis zatvorí a príčina zastavenia ešte trvá, najbližší cyklus menič zastaví podľa bežných pravidiel.", s["body"]),
        P("Teplotné warningy", s["h2"]),
        P("Warning je žltý, je na spodku karty a nemá tlačidlo Ack. Warning kondenzátora zmizne, až keď t_cond_in klesne pod ready_max mínus ready_hyst. Bez stability meniča ostáva medzi hranami. Pri stabilnom INVT warning aj STOP prídu až nad ready_max_stable plus ready_hyst. Pri výpadku vzorky teplôt warning kondenzátora zmizne. Warning výparníka zmizne nad ready_min plus ready_hyst a medzi hranami ostáva. Warning generátora zmizne až vtedy, keď obe štartovacie teploty držia start.hold_s. Výpadok vzorky ho nezmaže.", s["body"]),
        table(
            ["Warning", "Kedy vznikne", "Čo systém urobí"],
            [
                [
                    "t_gen_in pod ready_min mínus ready_hyst",
                    "Až keď je pod touto hranicou súvisle stop_hold_s.",
                    "Ak menič beží mimo servisu, dostane STOP. Sám sa zapne, až keď obe štartovacie teploty držia start.hold_s. V servise ostane len warning a menič beží ďalej.",
                ],
                [
                    "t_evap_in pod ready_min mínus ready_hyst",
                    "Až keď je pod touto hranicou súvisle stop_hold_s. Medzi hranami ostáva posledný stav.",
                    "Ak menič beží mimo servisu, dostane STOP. Sám sa zapne, až keď je t_evap_in nad ready_min plus ready_hyst súvisle start.hold_s a zároveň držia ostatné štartovacie podmienky. Servisný štart túto hranicu neberie. Neplatná vzorka automatický štart nepustí.",
                ],
                [
                    "t_cond_in nad ready_max alebo ready_max_stable plus ready_hyst",
                    "Bez stability nad ready_max plus ready_hyst súvisle stop_hold_s. Pri stabilnom INVT (PID v pásme invt_tolerance_kpa) až nad ready_max_stable plus ready_hyst súvisle stop_hold_s.",
                    "Ak menič beží mimo servisu, dostane STOP. Sám sa zapne, až keď obe teploty držia štartovaciu podmienku start.hold_s. Štart ostáva pod ready_max mínus ready_hyst.",
                ],
            ],
            [usable * 0.24, usable * 0.34, usable * 0.42],
        ),
        Spacer(1, 3),
        P("Automatický štart príde po zastavení od studeného výparníka, od studeného generátora, od horúceho kondenzátora, po kavitácii pri studenom generátore, alebo po zatvorení expanzného ventilu na closed_stop_percent. Pri ventile musí t_cond_in najprv prekročiť vypínaciu hranicu a až potom znova splniť štart. Parkovanie ventilu na valve.park_percent štart nespustí. STOP z karty, externý stop na S4 a porucha meniča túto obnovu zrušia a stroj ostane stáť.", s["body"]),
        P("Keď menič už stojí a teplota je mimo hranice, warning sa ukáže, ale stroj sa sám nespustí.", s["body"]),
        P("Povel STOP sa zapíše až na konci cyklu, v ktorom podmienka platí. Menič ho dostane pri ďalšom čítaní, po jednom cykle poll_period_s, a dobieha podľa svojho času spomalenia.", s["body"]),
        P("Tlak a kavitácia", s["h2"]),
        P("Rozhoduje <b>p_gen_prim_from_frq</b>, čiže AI2 meniča. Tlak p_gen_prim zo slučky i6 je iný snímač a túto hranicu nespúšťa. p_evap_prim a p_cond_prim sa merajú, na štart ani na kavitáciu sa nepoužívajú.", s["body"]),
        P("Červený alarm Cavitation vznikne, keď naraz platí:", s["body"]),
        P("• Menič beží, je online a nemá vlastnú poruchu. Vzorka meniča nie je staršia ako cavitation_max_age_s.", s["bullet"]),
        P("• Tlak AI2 už bol aspoň cavitation.min_kpa v tejto jazde, alebo v histórii za cavitation_arm_lookback_s.", s["bullet"]),
        P("• AI2 potom klesne pod cavitation.min_kpa a frekvencia dosiahne strop frequency_limit_hz. Register má krok 0,01 Hz, preto sa berie už od frequency_limit_hz mínus 0,02 Hz.", s["bullet"]),
        P("• Oboje trvá cavitation.confirm_s.", s["bullet"]),
        P("• t_gen_in je aspoň channels.t3.ready_min. Hysteréza túto hranicu neposúva. Ak teplota v tej chvíli chýba, berie sa to tiež ako alarm pre obsluhu.", s["bullet"]),
        Spacer(1, 2),
        P("Mimo servisu menič dostane STOP. Lišta ostane hore, kým obsluha v servise nestlačí Ack a príčina nezmizne. Až potom ide ručné RUN, a aj to len keď teploty dovoľujú štart. V servisnom behu ostane červený alarm aj mail, menič sa však nezastaví.", s["body"]),
        P("Ak je v okamihu kavitácie t_gen_in pod channels.t3.ready_min, červený alarm nevznikne. Mimo servisu sa menič len zastaví a po návrate oboch štartovacích teplôt na start.hold_s sa sám spustí. V servise sa nezastaví.", s["body"]),
        P("Rozbeh pod cavitation.min_kpa, kým frekvencia strop nedosiahla, alarm nie je. Po zastavení tlak spadne na dno. Ani to kavitácia nie je.", s["body"]),
        P("Ostatné hlásenia", s["h2"]),
        P("Červený alarm je hore pod menu. Kým nie je potvrdený a príčina trvá, bežné RUN nejde. Žltý warning je dole na karte.", s["body"]),
        table(
            ["Hlásenie", "Kedy", "Reakcia"],
            [
                ["Výpadok komunikácie", "alarms.comm_fail_cycles cyklov bez odpovede.", "Alarm. Menič a modul prúdovej slučky blokujú RUN. Modul teplôt a ventil nie."],
                ["Porucha meniča", "Stav FAULT alebo nenulový kód poruchy.", "Alarm. Štart až keď porucha zmizne a obsluha ju potvrdí."],
                ["Prúdová slučka i6, i7, i8", "Prúd mimo loop_low_ma až loop_high_ma a vzorka nie je staršia ako loop_max_age_s.", "Pri behu alarm a blokuje RUN. Pri státí len warning."],
                ["Porucha ventilu EM2RS", "Pohon ventilu hlási alarm.", "Alarm. Čerpadlo nezastaví."],
                ["Externý stop S4", "Rozopnutý bezpečnostný vstup meniča.", "Nie je alarm. Menič zastaví voľnobehom. RUN nejde, kým sa spínač nezopne."],
            ],
            [usable * 0.24, usable * 0.36, usable * 0.40],
        ),
        Spacer(1, 3),
        P("Po STOP, poruche meniča alebo výpadku komunikácie (alarms.comm_fail_cycles cyklov bez odpovede) odíde expanzný ventil na valve.park_percent, ak má platnú polohu po homingu, je bez alarmu a pohyb je ukončený. S platnou polohou Manual posun beží len pri potvrdenom behu meniča; pri stojacom alebo neznámom meniči master čakajúci posun aj opakovaný Homing zahodí. Prvý Homing bez platnej polohy ide aj vtedy. Do automatického dolaďovania sa vráti, až keď menič znova beží a regulácia sedí pri žiadanom tlaku.", s["body"]),
        P("0 % znamená, že expanzný ventil je úplne zatvorený. Prah automatického STOP je valve.closed_stop_percent. Keď počas behu skutočné otvorenie klesne na túto hodnotu alebo pod ňu, menič dostane STOP. Hodnota „na“ tento stop vypne. Žiadaná poloha ani následné parkovanie na valve.park_percent tento stop nespúšťajú a ani ho nezrušia. Opätovný štart čaká, kým t_cond_in prekročí stop hranu kondenzátora bez stability (ready_max plus ready_hyst). Stabilná hrana sa pri tejto obnove nepoužíva. Potom spolu s t_gen_in znova vydrží štartovaciu podmienku start.hold_s. Kým je t_evap_in na nízkej strane alebo vzorka chýba, ani tento štart neprejde. Ručný STOP, S4, porucha meniča a kavitácia ho zrušia. Blokujúci alarm ho len pozdrží: po Ack a odznení príčiny menič nabehne sám. Servisný beh pri zatvorenom ventile nezastavuje.", s["body"]),
        P("Alarmové maily", s["h2"]),
        P("Červený alarm odíde raz, v okamihu vzniku. Žltý warning mail nespúšťa. Ten istý alarm, kým trvá, sa znova neposiela. Keď sa warning zmení na alarm, mail odíde.", s["body"]),
        P("Predmet je ALARM, meno stroja a kód. V texte je zdroj, zariadenie, správa, detail, čas a či alarm blokuje chod. Na správu sa neodpovedá.", s["body"]),
        P("Príjemca je teraz remote.access.raspi@gmail.com, zoznam je v config/emails.yaml. Odosielateľ a prihlásenie k pošte sú v config/secrets.yaml, sekcia smtp. Oba súbory sa čítajú pri odoslaní, reštart služieb netreba. Sú dva pokusy. Keď pošta neprejde, alarm na karte ostane a chyba je v denníku mastera.", s["body"]),
    ]
    doc = BaseDocTemplate(
        str(OUT),
        pagesize=A4,
        title="Ejector Lozorno — teploty, tlaky, alarmy a warningy",
        author="Ejector Lozorno",
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body", showBoundary=0)
    doc.addPageTemplates([PageTemplate(id="main", frames=[frame], onPage=draw_page)])
    doc.build(story)
    print(OUT)


if __name__ == "__main__":
    build()
