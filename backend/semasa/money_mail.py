"""What one payment e-mail says (Wan, 26 Dec 2026: "Build the first three": transactions read every night).

Pure and without a model: each sender Semasa knows has a fixed rule, so the same mail always gives the same row and nothing of
Wan's bank goes to an AI. `parse(mail, own)` answers a list of dicts:

  * {"kind": "tx", ...}    money that moved: the columns of semasa_transactions, plus `_via`, `_vendor`, `_account` for bills.py
  * {"kind": "bill", ...}  a bill that arrived: vendor, account, statement date, due date, amount, arrears

A mail no rule knows gives []. A rule that finds no amount (it is only in the PDF) gives a row of 0.00 marked needs_check, never
a guess. Money whose owner or purpose the mail does not say is needs_check: it is in no total until Wan confirms it
(web/src/lib/transactions.js).

No account number, address or name of Wan's is in this file: the repo is public. `own` comes from settings.transactions."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from email.utils import parseaddr
from typing import Any

MYT = timedelta(hours=8)
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
MONTHS.update({"mac": 3, "mei": 5, "ogo": 8, "okt": 10, "dis": 12, "des": 12})
AMT = r"([\d,]+(?: ?\. ?\d{2}))"

# who may be read: the Gmail search is made from this list, so no other mail is ever fetched
SENDERS = (
    "ewallet@tngdigital.com.my",
    "service.atome.my",
    "alerts@gxbank.my",
    "hsbc.malaysia.notifications@hsbc.com.my",
    "ebkg@publicbank.com.my",
    "alert@bimb.com",
    "transnotice@connect.hongleong.com.my",
    "payment-noreply@email.tiktok.com",
    "noreply-invoice@commercial.tiktok.com",
    "no-reply@curlec.com",
    "no-reply@razorpay.com",
    "settlement.alerts@razorpay.com",
    "no-reply@adaptispay.com",
    "no-reply@time.com.my",
    "noreply@unifi.com.my",
    "unifibill@unifi.com.my",
    "do-not-reply-mytnb@tnb.com.my",
    "no_reply@email.apple.com",
    "stripe.com",
    "mail.anthropic.com",
    "supabase.com",
    "budgetpixel.com",
    "notifications@link.com",
    "payments-noreply@google.com",
    "noreply@github.com",
    "noreply@midtrans.com",
    "ticket@ktmb.com.my",
    "noreply@mail.shopeefood.com.my",
    "no-reply@lalamove.com",
    "notification@fiuu.com",
    "noreply@msctrustgate.com",
    "ezbizadmin@ssm.com.my",
)
SUBJECTS = ('"Your receipt from"', '"Pay@KL Payment Receipt"')
# the domains whose word Semasa takes: the senders above, and the council behind the one receipt found by its subject
DOMAINS = frozenset({s.rpartition("@")[2] for s in SENDERS} | {"dbkl.gov.my"})

CATEGORY_WORDS: tuple[tuple[str, str], ...] = (
    (
        "makan",
        r"eleven|my ?news|family ?mart|kk mart|99 speed|mcdonald|kfc|burger|pizza|restoran|restaurant|rest-|cafe|kopi|coffee|"
        r"starbucks|zus|tealive|sushi|sukiya|nasi|bistro|baker|cnfct|confection|tomyam|corner|serai|kitchen|dapur|food|makan|"
        r"checkers|hypermarket|lotus|giant|aeon co|grocer|econsave|mydin|tuk tuk",
    ),
    ("pengangkutan", r"shell|petronas|petron|caltex|bhp|parking|apsb|motor|tyre|tayar|grab|\btoll\b|rapid ?kl|lalamove"),
    ("perubatan", r"dentist|dental|klinik|clinic|hospital|farmasi|pharmacy|watsons|guardian|caring"),
    ("perjalanan", r"hotel|agoda|airasia|airlines|booking\.com|ktm berhad"),
    (
        "langganan",
        r"anthropic|claude|openai|chatgpt|canva|netflix|spotify|github|supabase|google|unshape|budgetpixel|heygen|render|"
        r"microsoft|cloudflare|apple",
    ),
    ("insurans", r"insuran|takaful|policystreet|bjak"),
    ("pendidikan", r"universiti|university|kolej|college|course|kursus"),
)
SOFTWARE_BOOK = "wsregulab"  # tools are the consultancy's until Wan says otherwise: needs_check, then learned


def money(text: Any) -> float | None:
    """'1,247.40', '29 .90', '92.117' (rupiah, only through idr()) → a number."""
    t = re.sub(r"[ ,]", "", str(text or ""))
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def day_of(text: Any) -> str:
    """The calendar day in 01-12-2026, 17-Nov-2026, 07 Dec 2026, December 3, 2026, 2026-11-02, 25DEC2026, 01Dec26, or ""."""
    t = str(text or "")
    try:
        if m := re.search(r"(20\d\d)-(\d\d)-(\d\d)", t):
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        if m := re.search(r"(?<!\d)(\d{1,2})[-/](\d{1,2})[-/](20\d\d|\d\d)(?!\d)", t):
            y = int(m[3])
            return date(y if y > 99 else 2000 + y, int(m[2]), int(m[1])).isoformat()
        if m := re.search(r"(?<!\d)(\d{1,2})[ -]*([A-Za-z]{3})[a-z]*[ ,-]*(20\d\d|\d\d)(?!\d)", t):
            if m[2].lower() in MONTHS:
                y = int(m[3])
                return date(y if y > 99 else 2000 + y, MONTHS[m[2].lower()], int(m[1])).isoformat()
        if m := re.search(r"([A-Za-z]{3})[a-z]* (\d{1,2}),? (20\d\d)", t):
            if m[1].lower() in MONTHS:
                return date(int(m[3]), MONTHS[m[1].lower()], int(m[2])).isoformat()
    except ValueError:
        return ""
    return ""


def _find(pattern: str, text: str) -> str:
    m = re.search(pattern, text, re.I | re.S)
    return " ".join(m[1].split()) if m else ""


def title(name: str) -> str:
    """MR TUK TUK → Mr Tuk Tuk; a name already in small letters is left as it is."""
    n = " ".join(str(name or "").split()).strip(" .-*")
    return n.title() if n.isupper() else n


def category(merchant: str) -> str:
    for cat, words in CATEGORY_WORDS:
        if re.search(words, merchant, re.I):
            return cat
    return ""


def is_own(name: str, own: dict[str, Any]) -> bool:
    """A sender that is Wan himself. Banks cut a long name ("... BIN ALK"), so the start of either is enough."""
    n = re.sub(r"[^a-z]", "", str(name or "").lower())
    for x in own.get("names") or []:
        o = re.sub(r"[^a-z]", "", str(x).lower())
        if o and len(n) >= 10 and (o.startswith(n) or n.startswith(o)):
            return True
    return False


def _mask(mail: str) -> str:
    user, _, host = mail.partition("@")
    return f"{user[:3]}***@{host}" if host else "***"


# ---- who really sent it (26 Dec 2026) -----------------------------------------------------------------------
def address(raw: Any) -> str:
    """The address in a From header. The name in front of it is the sender's own words, so a mail "from" `"<alerts@bank>" <x@y>`
    is from x@y; the first thing in angle brackets used to be believed. A name with an unquoted comma defeats the parser:
    the address then is what closes the line."""
    text = str(raw or "").strip()
    end = re.search(r"<([^<>\s]+@[^<>\s]+)>$", text)
    found = (parseaddr(text)[1] or (end[1] if end else "")).strip().lower()
    return found if re.fullmatch(r"[^\s<>@\"]+@[a-z0-9.-]+\.[a-z]{2,}", found) else ""


def _clauses(header: str) -> list[str]:
    """An Authentication-Results header cut at its semicolons, without comments and quoted text: a sender chooses some of the
    words in those, and could write a verdict there. [] when a bracket or a quote never closes."""
    out, depth, quoted, skip = [""], 0, False, False
    for c in header:
        if skip:
            skip = False
        elif c == "\\" and (quoted or depth):
            skip = True
        elif quoted:
            quoted = c != '"'
        elif c == '"':
            quoted = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth < 0:
                return []
        elif depth:
            continue
        elif c == ";":
            out.append("")
        else:
            out[-1] += c
    return [] if quoted or depth or skip else [" ".join(x.split()).lower() for x in out]


def _same_owner(a: str, b: str) -> bool:
    short, long = sorted((a.strip("."), b.strip(".")), key=len)
    public = re.fullmatch(r"(com|co|gov|org|net|edu|or|go|ac)\.[a-z]{2}", short)  # com.my is nobody's own domain
    if public or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", short):
        return False
    return long == short or long.endswith("." + short)


def verified(mail: dict[str, Any]) -> bool:
    """Did Gmail itself confirm that this mail comes from the bank or biller it names? `mail["auth"]` is the topmost
    Authentication-Results header, the one Gmail writes on arrival. DMARC decides; for a company that publishes none, a DKIM or
    SPF pass for its own domain does. Nothing to read, or anything odd in it, is no."""
    domain = str(mail.get("sender") or "").lower().rpartition("@")[2]
    if not any(domain == d or domain.endswith("." + d) for d in DOMAINS):
        return False
    server, *results = _clauses(str(mail.get("auth") or "")) or [""]
    if server.split(" ")[0] != "mx.google.com":
        return False
    found = [m for x in results if (m := re.match(r"([a-z]+)=([a-z]+)(.*)", x))]
    read = [(m[1], m[2], dict(re.findall(r"([a-z.-]+)=(\S+)", m[3]))) for m in found]
    dmarc = [(how, seen) for name, how, seen in read if name == "dmarc"]
    if dmarc:
        return len(dmarc) == 1 and dmarc[0][0] == "pass" and _same_owner(dmarc[0][1].get("header.from", ""), domain)
    for name, how, seen in read:
        who = {"dkim": seen.get("header.i") or seen.get("header.d"), "spf": seen.get("smtp.mailfrom")}.get(name)
        if how == "pass" and who and _same_owner(who.rpartition("@")[2], domain):
            return True
    return False


def parse(mail: dict[str, Any], own: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """`mail`: {id, at (ISO), sender, subject, text}. `own`: {names, emails, book} (book: whose mailbox, "" = personal)."""
    own = own or {}
    sender, subject = str(mail.get("sender") or "").lower(), " ".join(str(mail.get("subject") or "").split())
    text = " ".join(str(mail.get("text") or "").split())
    try:
        at = datetime.fromisoformat(str(mail.get("at") or "").replace("Z", "+00:00"))
        arrived = ((at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(UTC) + MYT).date().isoformat()
    except ValueError:
        return []

    def tx(merchant: str, amount: float | None, **kw: Any) -> list[dict[str, Any]]:
        row = {
            "kind": "tx",
            "tx_date": arrived,
            "direction": "out",
            "merchant": merchant[:120],
            "description": "",
            "amount": amount,
            "currency": "MYR",
            "amount_myr": None,
            "category": "lain",
            "method": "",
            "account_last4": "",
            "reference": "",
            "business_id": None,
            "needs_check": False,
            "notes": "",
            "_via": "receipt",
            "_vendor": "",
            "_account": "",
            **kw,
        }
        row["tx_date"] = row["tx_date"] or arrived
        if row["amount"] is None:
            row.update(amount=0.0, needs_check=True, notes="Jumlah ada dalam lampiran e-mel sahaja: isi di sini")
        if str(row["currency"]) != "MYR" and row["direction"] == "out" and not row["amount_myr"]:
            row["amount_myr"] = None
        return [row]

    def bill(
        vendor: str, account: str, stated: str, due: str, amount: float | None, arrears: float = 0.0
    ) -> list[dict[str, Any]]:
        if not due or amount is None:
            return []
        return [
            {
                "kind": "bill",
                "vendor": vendor,
                "account": account,
                "stated": stated or arrived,
                "due": due,
                "amount": amount,
                "arrears": round(max(0.0, arrears), 2),
            }
        ]

    tool = {"category": "langganan", "business_id": SOFTWARE_BOOK, "needs_check": True}

    # ---- wallets, cards and banks ----
    if sender == "ewallet@tngdigital.com.my" and "reload invoice" in subject.lower():
        found = re.findall(rf"(?:RM|MYR|Amount|Total)[^\d]{{0,25}}{AMT}", text, re.I)
        return tx(
            "Touch 'n Go eWallet",
            money(found[-1]) if found else None,
            tx_date=day_of(_find(r"Transaction Date ?: ?(\S+)", text)),
            direction="transfer",
            description="Tambah nilai eWallet",
            method="card",
            _via="card",
            account_last4=_find(r"Card Number ?: ?[*•. ]*(\d{4})", text),
        )
    if sender.endswith("service.atome.my"):
        how = r"using (?:your Atome Card ending in \*?(\d{4})|DuitNow QR)"
        m = re.search(rf"payment of RM ?{AMT} for (.+?) {how}", text, re.I)
        if not m or "declined" in subject.lower():
            return []
        name = title(m[2])
        cat = category(name)
        known = {"category": cat or "lain", "needs_check": not cat, **(tool if cat == "langganan" else {})}
        return tx(
            name,
            money(m[1]),
            description="Bayaran Atome Card",
            method="Atome Card",
            account_last4=m[3] or "",
            _via="card",
            _vendor=_first_word(name),
            **known,
        )
    if sender == "alerts@gxbank.my":
        if m := re.search(rf"You paid RM ?{AMT} to your FlexiCredit account on (\S+)", text, re.I):
            return tx(
                "GXBank FlexiCredit",
                money(m[1]),
                tx_date=day_of(m[2]),
                description="Bayaran pinjaman",
                category="pinjaman",
                method="GXBank",
                _via="bank",
                _vendor="gx flexicredit",
            )
        if m := re.search(rf"transaction of RM ?{AMT} to (.+?) on (\d\d \w{{3}} 20\d\d) is successful", text, re.I):
            name, mine = title(m[2]), is_own(m[2], own)
            cat = "" if mine else category(name)
            return tx(
                "Akaun sendiri" if mine else name,
                money(m[1]),
                tx_date=day_of(m[3]),
                method="GXBank",
                _via="bank",
                direction="transfer" if mine else "out",
                category=cat or "lain",
                needs_check=not (mine or cat),
                _vendor=_first_word(name),
                description="Pindahan GXBank" if "transfer" in subject.lower() else "Bayaran GXBank",
            )
        if m := re.search(rf"received RM ?{AMT} from (.+?)\.(?: |$)", text, re.I):
            mine = is_own(m[2], own)
            return tx(
                "Akaun sendiri" if mine else title(m[2]),
                money(m[1]),
                method="GXBank",
                _via="bank",
                needs_check=not mine,
                direction="transfer" if mine else "in",
                description="Wang masuk ke GXBank",
            )
        return []
    if sender.startswith("hsbc.malaysia.notifications@") and "funds received" in subject.lower():
        m = re.search(
            rf"Transaction Date: ?(\S+) Amount: ?MYR ?{AMT} Account Type: ?(.+?) "
            r"Account Number: ?[* ]*(\d{4}) From: ?(.+?)(?: Thanks|$)",
            text,
            re.I,
        )
        if not m:
            return []
        mine, card = is_own(m[5], own), bool(re.search(r"card|visa", m[3], re.I))
        return tx(
            "Kad kredit HSBC" if card else "HSBC",
            money(m[2]),
            tx_date=day_of(m[1]),
            method="DuitNow",
            account_last4=m[4],
            _via="bank",
            direction="transfer" if mine or card else "in",
            category="pinjaman" if card else "lain",
            needs_check=not mine,
            description="Bayaran ke kad kredit sendiri" if mine and card else "Wang masuk",
        )
    if sender == "ebkg@publicbank.com.my" and "receipt" in subject.lower():
        amount, who = money(_find(rf"Transaction Amount ?: ?RM ?{AMT}", text)), _find(r"From ?: ?(\S+)", text)
        start = re.sub(r"[^a-z]", "", who.lower())
        mine = bool(start) and any(re.sub(r"[^a-z]", "", str(x).lower()).startswith(start) for x in own.get("names") or [])
        return tx(
            f"{who} (nama ditutup bank)" if who else "DuitNow QR",
            amount,
            tx_date=day_of(_find(r"Date & Time ?: ?(\S+)", text)),
            direction="transfer" if mine else "in",
            category="lain" if mine else "pendapatan",
            method="DuitNow QR",
            _via="bank",
            business_id="wsregulab",
            needs_check=True,
            reference=_find(r"Transaction Ref\.? ?: ?(\w+)", text),
            description="DuitNow QR masuk ke akaun Public Bank WS REGULAB",
        )
    if sender == "alert@bimb.com" and "inward" in subject.lower():
        return tx(
            "DuitNow masuk ke Bank Islam",
            money(_find(rf"Amount ?: ?RM ?{AMT}", text)),
            tx_date=day_of(_find(r"Date ?: ?(\S+)", text)),
            direction="transfer",
            method="DuitNow",
            needs_check=True,
            _via="bank",
            description="Penghantar tidak dinyatakan; mungkin pindahan sendiri",
        )
    if sender.startswith("transnotice@") and "received a payment" in subject.lower():
        m = re.search(rf"Date & Time: ?(\S+) (\S+) Account Number: ?[x-]*(\d{{4}}) Amount: ?RM ?{AMT}", text, re.I)
        if not m:
            return []
        return tx(
            "Pembayar tidak dinamakan",
            money(m[4]),
            tx_date=day_of(m[1]),
            direction="in",
            category="pendapatan",
            method="Hong Leong",
            account_last4=m[3],
            reference=m[2],
            business_id=own.get("book") or None,
            needs_check=True,
            _via="bank",
            description="Wang masuk; bank tidak menyebut pembayar",
        )

    # ---- shops, marketplaces and the payment gateway ----
    if sender == "payment-noreply@email.tiktok.com" and (
        m := re.search(rf"(?:Jumlah pengeluaran|Withdrawal amount): ?MYR ?{AMT}", text, re.I)
    ):
        stamp = re.search(r"(20\d\d-\d\d-\d\d) (\d\d):\d\d:\d\d UTC", text)
        when = (datetime.fromisoformat(f"{stamp[1]}T{stamp[2]}:00:00") + MYT).date().isoformat() if stamp else ""
        return tx(
            "TikTok Shop (bayaran penjual)",
            money(m[1]),
            tx_date=when,
            direction="in",
            category="pendapatan",
            method="Bank transfer",
            business_id=own.get("book") or None,
            account_last4=_find(r"\*{4,}(\d{4})", text),
            _via="shop",
            description="Baki kedai dikeluarkan ke bank; bersih, bukan jualan kasar",
        )
    if sender == "noreply-invoice@commercial.tiktok.com" and "receipt" in subject.lower():
        return tx(
            "TikTok Ads",
            None,
            category="iklan",
            business_id=own.get("book") or None,
            reference=_find(r"(MYTT\w+)", subject),
            method="TikTok Ads",
        )
    if sender == "no-reply@curlec.com":
        shop = re.search(r"^Razorpay Curlec \| Payment successful for (.+)", subject, re.I)  # the other copy is the payer's own
        if not shop:
            return []
        payer = _find(r"Customer Details ([\w.+-]+@[\w.-]+)", text)
        mine = payer.lower() in {str(x).lower() for x in own.get("emails") or []}
        amount = money(_find(rf"Amount RM ?{AMT}", text))
        return tx(
            "Curlec (Razorpay), ujian sendiri" if mine else f"Curlec (Razorpay), pelanggan {_mask(payer)}",
            amount,
            method="Curlec",
            direction="transfer" if mine else "in",
            category="lain" if mine else "pendapatan",
            _via="gateway",
            business_id="valorith" if "valorith" in shop[1].lower() else "wsregulab",
            reference=_find(r"(pay_\w+)", text),
            description="Ujian bayaran sendiri" if mine else "Pelanggan bayar di halaman tempahan (sebelum caj Curlec)",
        )
    if sender == "no-reply@razorpay.com":
        if "refund successful for" not in subject.lower():
            return []
        payer = _find(r"Email ([\w.+-]+@[\w.-]+)", text).lower()
        mine = payer in {str(x).lower() for x in own.get("emails") or []}
        return tx(
            "Curlec (Razorpay), pulangan",
            money(_find(rf"RM ?{AMT} Refund", text)),
            tx_date=day_of(_find(r"Initiated On (\d+ \w+, 20\d\d)", text)),
            direction="transfer" if mine else "out",
            business_id="valorith" if "valorith" in subject.lower() else "wsregulab",
            needs_check=not mine,
            reference=_find(r"(rfnd_\w+)", text),
            description="Pulangan ujian sendiri" if mine else "Pulangan kepada pelanggan",
            _via="gateway",
        )
    if sender == "settlement.alerts@razorpay.com":
        return tx(
            "Curlec (Razorpay), bayaran ke bank",
            money(_find(rf"settlement of (?:amount )?RM ?{AMT}", text)),
            direction="transfer",
            business_id=own.get("book") or "wsregulab",
            reference=_find(r"Settlement ID (\w+)", text),
            _via="gateway",
            account_last4=_find(r"Account no\.? [X-]*(\d{4})", text),
            description="Kutipan Curlec dihantar ke akaun bank",
        )

    # ---- bills ----
    if sender == "no-reply@adaptispay.com" and (m := re.match(r"(.+?) - Payment details", subject)):
        return tx(
            m[1],
            money(_find(rf"Amount RM ?{AMT}", text)),
            tx_date=day_of(_find(r"Date (\d+ \w+ 20\d\d)", text)),
            category="utiliti",
            method=_find(r"Payment Method (.+?) Transaction Type", text)[:40],
            reference=_find(r"Reference Number (\w+)", text),
            description="Bayaran bil",
            _vendor=_first_word(m[1]),
        )
    if sender == "no-reply@time.com.my":
        account = _find(r"Account No\.? ?(\d+)", text)
        if m := re.search(rf"Payment Date (.+?) Total Payment Made RM ?{AMT}", text, re.I):
            return tx(
                "TIME dotCom",
                money(m[2]),
                tx_date=day_of(m[1]),
                category="utiliti",
                account_last4=account[-4:],
                description="Bayaran bil internet",
                _vendor="time",
                _account=account,
            )
        if m := re.search(rf"Statement Date (.+?) Payment Due Date (.+?) Total amount due RM ?{AMT}", text, re.I):
            return bill("time", account, day_of(m[1]), day_of(m[2]), money(m[3]))
        return []
    if sender in ("noreply@unifi.com.my", "unifibill@unifi.com.my"):
        if m := re.search(rf"Payment Date (\S+).*?Billing Account (\d+).*?Paid Amount RM ?{AMT}", text, re.I):
            return tx(
                "Unifi (TM)",
                money(m[3]),
                tx_date=day_of(m[1]),
                category="utiliti",
                account_last4=m[2][-4:],
                description="Bayaran bil Unifi",
                reference=_find(r"Receipt (\w+)", text),
                _vendor="unifi",
                _account=m[2],
            )
        if "ready" in subject.lower() and (
            m := re.search(r"Account: ?(\d+) Bill date: ?(.+?) Bill due by: ?(.+?) (?:Total|Outstanding|Amount)", text, re.I)
        ):
            total = money(_find(rf"(?:Amount Payable|Total Amount Due|Outstanding amount): ?RM ?{AMT}", text))
            now = money(_find(rf"Current Charges: ?RM ?{AMT}", text))
            return bill("unifi", m[1], day_of(m[2]), day_of(m[3]), total, (total or 0) - now if now is not None else 0)
        return []
    if sender == "do-not-reply-mytnb@tnb.com.my" and "successful" in subject.lower():
        account = _find(r"ACCOUNT NUMBER (\d+)", text)
        return tx(
            "Tenaga Nasional (TNB)",
            money(_find(rf"AMOUNT \(RM\) {AMT}", text)),
            tx_date=day_of(_find(r"TRANSACTION DATE (\S+)", text)),
            category="utiliti",
            method=_find(r"TRANSACTION METHOD (\S+)", text)[:20],
            account_last4=account[-4:],
            description="Bil elektrik",
            reference=_find(r"REFERENCE NUMBER (\w+)", text),
            _vendor="tnb",
            _account=account,
        )
    if sender == "notification@fiuu.com" and "payment success" in subject.lower():
        what, shop = _find(r"Service Items (.+?) Payment Method", text), re.sub(r"\d+$", "", _find(r"Merchant Name (\S+)", text))
        return tx(
            title(shop) or "Fiuu",
            money(_find(rf"MYR ?{AMT}", text)),
            tx_date=day_of(_find(r"Transaction Date/Time (\S+)", text)),
            method=_find(r"Payment Method (.+?) Order Number", text)[:40],
            reference=_find(r"Transaction ID (\w+)", text),
            description=what[:120],
            category=category(f"{what} {shop}") or "lain",
            needs_check=not category(f"{what} {shop}"),
            _vendor=_first_word(shop),
            _account=_find(r"\b([A-Z]{1,3} ?\d{1,4}[A-Z]?)\b", what).replace(" ", ""),
        )

    # ---- software and apps ----
    if sender == "no_reply@email.apple.com" and "invoice" in subject.lower():
        sub, tax = money(_find(rf"Subtotal RM ?{AMT}", text)), money(_find(rf"SST charged at \d+% RM ?{AMT}", text))
        amount = round(sub + tax, 2) if sub is not None and tax is not None else money(_find(rf"RM ?{AMT}", text))
        what = _find(r"Apple Account: ?\S+ (.+?) (?:Renews|RM)", text)
        cloud = "icloud" in what.lower()
        return tx(
            "Apple" if cloud else "Apple App Store",
            amount,
            tx_date=day_of(_find(r"Invoice[ -]+(\d+ \w+ 20\d\d)", text)),
            category="langganan",
            description=what[:120],
            reference=_find(r"Order ID: ?(\w+)", text),
            needs_check=not cloud,
            _vendor="apple icloud" if cloud else "apple app",
        )
    if m := re.search(r"^Your receipt from (.+?) #", subject):
        if not re.search(r"(stripe\.com|anthropic\.com|budgetpixel\.com|supabase\.com)$|^invoice\+statements", sender):
            return []
        name = re.sub(r",? (Inc|PBC|Ltd|LLC|Pte|Technology|AI)\b\.?", "", m[1]).strip(" .,") or m[1]
        cur, amount = _foreign(text, r"Amount paid")
        return tx(
            name,
            amount,
            tx_date=day_of(_find(r"Paid (?:on )?(\w+ \d+, 20\d\d)", text)),
            currency=cur,
            amount_myr=_charged(text),
            account_last4=_find(r"(?:with|method) - (\d{4})", text),
            reference=_find(r"#(\d[\d-]+)", subject),
            description="Resit perisian",
            _vendor=_first_word(name),
            **tool,
        )
    if sender == "notifications@link.com" and subject.lower().endswith("receipt"):
        name = re.sub(r",? (Inc|Ltd|LLC)\b\.?$", "", _find(r"^Your (.+?) receipt$", subject)) or "Link"
        cur, amount = _foreign(text, re.escape(name) + r"(?:,? (?:Inc|Ltd|LLC))?")
        if not amount:
            return []  # a $0.00 receipt is a trial or a cancelled plan
        return tx(
            name,
            amount,
            tx_date=day_of(_find(r"Date (\w+ \d+, 20\d\d)", text)),
            currency=cur,
            amount_myr=_charged(text),
            method="Link",
            account_last4=_find(r"•+ ?(\d{4})", text),
            reference=_find(r"Receipt number ([\d-]+)", text),
            description="Resit perisian",
            _vendor=_first_word(name),
            **tool,
        )
    if sender == "payments-noreply@google.com":
        if m := re.search(
            rf"payment of MYR ?{AMT} \(reference (.+?) on .*?(\d{{4}})\) was applied to (.+?) on (\w+ \d+, 20\d\d)", text, re.I
        ):
            name = "Google Cloud" if "cloud" in m[4].lower() else title(m[4])
            return tx(
                name,
                money(m[1]),
                tx_date=day_of(m[5]),
                account_last4=m[3],
                reference=m[2][:60],
                description="Bayaran Google",
                _vendor=name.lower(),
                **tool,
            )
        if re.search(r"Google Workspace: Your invoice is available", subject, re.I):
            return tx(
                "Google Workspace", None, reference=_find(r"Invoice number (\d+)", text), _vendor="google workspace", **tool
            )
        return []
    if sender.endswith("supabase.com") and subject.lower().startswith("payment received"):
        return tx("Supabase", None, reference=_find(r"#([\w-]+)", subject), _vendor="supabase", **tool)
    if sender == "noreply@github.com" and "payment receipt" in subject.lower():
        return tx(
            "GitHub",
            money(_find(rf"Total: ?\${AMT}", text)),
            currency="USD",
            method="Visa",
            account_last4=_find(r"\*+ (\d{4})\)", text),
            reference=_find(r"Transaction ID: ?(\w+)", text),
            description="GitHub",
            _vendor="github",
            **tool,
        )
    if sender == "noreply@midtrans.com" and "terima kasih" in subject.lower():
        raw = _find(r"Total Pembayaran IDR ([\d.]+)", text).replace(".", "")
        return tx(
            f"{_find(r'Anda - (.+?) - ', subject) or 'Kedai'} (Midtrans)",
            float(raw) if raw else None,
            currency="IDR",
            reference=_find(r"ID Pesanan (\w+)", text),
            description="Tambah kredit API (rupiah)",
            tx_date=arrived,
            _vendor="kiosapi",
            **tool,
        )
    if sender == "noreply@msctrustgate.com" and "acknowledgement" in subject.lower():
        return tx("MSC Trustgate", None, category="bekalan", business_id=SOFTWARE_BOOK)

    if sender == "ezbizadmin@ssm.com.my" and "notification payment" in subject.lower():
        return tx(
            "SSM (EzBiz)",
            money(_find(rf"Amount ?: ?RM ?{AMT}", text)),
            tx_date=day_of(_find(r"Receipt Date ?: ?(\S+)", text)),
            category="pejabat",
            needs_check=True,
            reference=_find(r"Receipt No\. ?: ?(\w+)", text),
            description="Pendaftaran atau pembaharuan perniagaan",
            notes="Perniagaan yang mana? Sahkan",
        )

    # ---- getting about and food ----
    if sender == "ticket@ktmb.com.my":
        amounts = re.findall(rf"(?:Total|Amount)[^\d]{{0,40}}{AMT}", text, re.I)
        return tx(
            "KTM Berhad",
            money(amounts[-1]) if amounts else None,
            category="perjalanan",
            description="Tiket kereta api",
            reference=_find(r"Booking No\. (\w+)", subject),
        )
    if sender == "noreply@mail.shopeefood.com.my":
        return tx(
            "ShopeeFood",
            money(_find(rf"Total \(INCL\. TAX\): ?RM ?{AMT}", text)),
            category="makan",
            description=_find(r"Store Name: ?(.+?)(?: Order| Delivery|$)", text)[:80],
        )
    if sender == "no-reply@lalamove.com" and "receipt" in subject.lower():
        return tx(
            "Lalamove",
            money(_find(rf"Total Price \(MYR\) ?RM ?{AMT}", text)),
            category="pengangkutan",
            needs_check=True,
            description="Penghantaran",
            tx_date=day_of(_find(r"\w{3}, (\d+ \w+ 20\d\d)", text)),
            reference=_find(r"Order ID: ?(\d+)", text)[-6:],
            notes="Peribadi atau perniagaan? Sahkan",
        )
    if "pay@kl payment receipt" in subject.lower() and "dewan bandaraya" in text.lower():
        return tx(
            "DBKL (Pay@KL)",
            money(_find(rf"Total Amount \(RM\) ?: ?RM ?{AMT}", text)),
            tx_date=day_of(_find(r"Payment Date ?: ?(\S+)", text)),
            category="pengangkutan",
            description=_find(r"Transaction Type ?: ?(\w+)", text)[:60],
            reference=_find(r"Transaction No\. ?: ?(\w+)", text),
        )
    return []


def _first_word(name: str) -> str:
    """The word that names a company in what a card prints: 'ANTHROPIC* CLAUDE SUB' → 'anthropic'."""
    return next((w for w in re.findall(r"[a-z]+", name.lower()) if len(w) >= 4), "")


SIGNS = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP", "S$": "SGD", "RM": "MYR"}


def _foreign(text: str, after: str) -> tuple[str, float | None]:
    m = re.search(rf"{after}\.? *(US\$|S\$|\$|€|£|RM) ?{AMT}", text, re.I)
    return (SIGNS.get(m[1].upper(), "USD"), money(m[2])) if m else ("USD", None)


def _charged(text: str) -> float | None:
    return money(_find(rf"Charged RM ?{AMT} using", text))
