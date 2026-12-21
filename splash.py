"""The splash screen shown while the Workbench loads.

Plain tkinter only (no customtkinter), so it can appear before the heavy imports: ExchangeAdminWorkbench.main()
shows it, imports the app step by step, builds the main window hidden, then App.preload() builds every section
while the bar fills. The main window appears with every tab ready, and the splash closes.

It is a second Tk interpreter next to the App's; it never becomes tkinter's default root (so StringVars and images
the app creates without a master still belong to the App), and it is destroyed before App.mainloop() starts.

Settings › Splash screen: on/off (cfg["splash_show"]) and style (cfg["splash_style"]: "blue" or "appearance").
"""

import os
import random
import sys
import time
import tkinter as tk

from version import APP_NAME, APP_VERSION, COPYRIGHT

PHRASES = [
    "Putting the power in PowerShell for Exchange\u2026",
    "Preparing to take over the world\u2026 or just a few mailboxes",
    'Warming up the mail servers (the friendly ones)',
    "Counting every mailbox so you don't have to\u2026",
    "Untangling distribution lists\u2026",
    "Asking Recoverable Items to make some room\u2026",
    "Polishing the Purge Wizard's wand\u2026",
    "Lining up the cmdlets in alphabetical order\u2026",
    "Teaching inbox rules some manners\u2026",
    "Checking that the quarantine is still quarantined\u2026",
    "Convincing the archive it's not full yet\u2026",
    "Getting Get-Mailbox ready to get mailboxes\u2026",
    "Sharpening the message trace\u2026",
    "Feeding the hamsters that run Exchange Online\u2026",
    "Tidying up the Global Address List\u2026",
    "Reticulating retention policies\u2026",
    "Bribing the throttling policy with cookies\u2026",
    "Finding out who really has Full Access\u2026",
    "Reminding Send As who it is\u2026",
    "Locating the reply-all button so we can hide it\u2026",
    "Rounding up stray shared mailboxes\u2026",
    "Dusting off the out-of-office replies\u2026",
    "Negotiating with the spam filter\u2026",
    'Persuading Outlook to sync. Again.',
    "Herding mail-enabled security groups\u2026",
    "Asking Microsoft Graph nicely\u2026",
    "Translating error codes into English\u2026",
    "Looking for 0x80040200 under the couch\u2026",
    "Making sure the mailbox isn't 99.9% full\u2026",
    "Checking the litigation hold isn't holding a grudge\u2026",
    "Defragmenting the coffee machine\u2026",
    "Assigning licenses to people who actually need them\u2026",
    "Resetting passwords nobody will remember\u2026",
    "Telling MFA we're really us\u2026",
    "Untangling nested groups within groups within groups\u2026",
    "Calming down the Recoverable Items quota\u2026",
    "Explaining to Delay Hold that it can go now\u2026",
    "Polishing the dashboard tiles until they shine\u2026",
    "Making the progress bars feel useful\u2026",
    "Putting the 'admin' in Exchange Admin Workbench\u2026",
    "Opening PowerShell, carefully\u2026",
    "Checking under the hood of Exchange Online\u2026",
    "Practicing our Disconnect-ExchangeOnline goodbyes\u2026",
    "Loading 1,000 tiny helpful buttons\u2026",
    "Counting to ten before purging anything\u2026",
    "Teaching the assistant a few new words\u2026",
    "Rehearsing the words “it's not us, it's Microsoft”",
    "Checking the service health dot is still green\u2026",
    "Lining up the reports for their export photo\u2026",
    "Turning 50 GB of mail into a tidy number\u2026",
    "Making sure nobody forwards the CEO's mail to Gmail\u2026",
    "Looking for inbox rules named “.”",
    "Sweeping the Deleted Items folder\u2026",
    "Checking who's still using that 2009 distribution list\u2026",
    "Gently waking up the SharePoint admin\u2026",
    "Asking OneDrive where it put that file\u2026",
    "Herding Teams channels into a straight line\u2026",
    "Making a fresh pot of cmdlets\u2026",
    "Brushing up on Search-UnifiedAuditLog trivia\u2026",
    "Calibrating the “are you sure?” boxes\u2026",
    "Getting the safe buttons in front of the scary ones\u2026",
    "Labeling everything that can't be undone\u2026",
    "Measuring archive mailboxes with a very long ruler\u2026",
    "Reminding auto-expanding archiving it can expand\u2026",
    "Finding the one mailbox that's always full\u2026",
    "Persuading Purview to share\u2026",
    "Asking the compliance search to search compliantly\u2026",
    "Bringing order to the Global Address List\u2026",
    'Patiently waiting for replication. Still waiting.',
    "Making the console scroll at a respectable speed\u2026",
    "Turning red tiles into green tiles\u2026",
    "Checking that Contoso is still fictional\u2026",
    "Folding the favorites neatly\u2026",
    "Plugging in the status lights\u2026",
    "Pretending this is the slow part\u2026",
    "Looking for the mailbox someone named “test2”",
    "Lining up help topics in order of panic\u2026",
    "Pouring coffee for the PowerShell sessions\u2026",
    "Tightening the bolts on the Purge Wizard\u2026",
    "Collecting every “why isn't this person getting email?”",
    "Giving the quarantine a quick once-over\u2026",
    "Making sure the shared mailbox doesn't need a license (yet)",
    "Teaching the sidebar to sit up straight\u2026",
    "Reading the fine print in the retention policy\u2026",
    "Untangling who owns that Microsoft 365 group\u2026",
    "Putting the guests on the guest list\u2026",
    "Checking every room mailbox has a chair\u2026",
    'Getting the blocked senders unblocked (the good ones)',
    "Practicing the phrase “have you tried signing out and back in?”",
    "Charging the flux capacitor for the message trace\u2026",
    "Finding mail that went to the wrong Ben\u2026",
    "Hiding the scary buttons behind a checkbox\u2026",
    "Waking up the Entra ID hamsters too\u2026",
    "Spell-checking the error messages\u2026",
    "Lining up the tabs alphabetically, as requested\u2026",
    "Making Monday feel a little less like Monday\u2026",
    "Getting your tenant's coffee order right\u2026",
    "Loading enough caution for a whole tenant\u2026",
    "Double-checking that nothing here can be undone by accident\u2026",
    "Have you tried turning it off and on again?",
    "Unplugging it and plugging it back in\u2026",
    "Checking for problems between the chair and the keyboard\u2026",
    "Looking for a PEBKAC in the event log\u2026",
    "Asking if it's plugged in. It's always the cable.",
    "Clearing the cache. And the other cache.",
    "It works on my machine\u2026",
    "Logging an ID-10-T error, very discreetly\u2026",
    "Rebooting the router, just in case\u2026",
    "Checking if the Caps Lock key is on\u2026",
    "Closing all 47 browser tabs\u2026",
    "Replying “did you restart it?” to every ticket\u2026",
    "Pressing any key (still looking for the Any key)",
    "Finding out what “it just stopped working” means\u2026",
    "Asking “what changed?” and hearing “nothing”",
    "Blaming DNS. It's always DNS.",
    "Waiting for the Windows Update to finish 1 of 437\u2026",
    "Checking the email isn't in Junk. It's in Junk.",
    "Recovering the email they “definitely didn't delete”",
    "Telling the printer we're not afraid of it\u2026",
    "Did you check the Spam folder? Check it again.",
    "Asking “have you restarted since Tuesday?”",
    "Turning it off and on again. Twice, for luck.",
    "Waiting for the user to read the error message\u2026",
    "Locating the cup holder (it's the CD tray)",
    "Searching for the “make it work” button\u2026",
    "Explaining that the cloud is just someone else's computer\u2026",
    "Restarting Outlook in safe mode\u2026",
    "Asking which “the system” they mean\u2026",
    "Sending the “please reply with a screenshot” email\u2026",
    "Checking it's not just the monitor that's off\u2026",
    "Confirming the Wi-Fi is, in fact, on\u2026",
    "Finding the sticky note with the password on it\u2026",
    "Telling the printer it's a good printer\u2026",
    "Looking for the “I didn't touch anything” logs\u2026",
    "Escalating to someone who will also restart it\u2026",
    "Holding for the next available technician\u2026",
    "Asking if they've tried a different browser\u2026",
    "Wiggling the cable. Professionally.",
    "Reading the manual, just this once\u2026",
    "Closing the ticket marked “urgent” from 2019\u2026",
    "Turning the Caps Lock off for the hundredth time\u2026",
    "Updating the “days since last outage” sign\u2026",
    "Searching the internet for the exact error message\u2026",
    "Rebooting the coffee machine. That one's critical.",
    "Be an adult: don't just hate Mondays. Hate every day of the week equally.",
    "Almost there. Probably.",
]

STYLES = {
    # bg, card top, card bottom, title, text, muted, bar track, bar fill, border
    "blue": dict(bg="#1E5BD8", top="#2466E6", bottom="#13306E", title="#FFFFFF", text="#E3ECFF", muted="#AFC6F5",
                 track="#0F2A63", fill="#7FB0FF", border="#3D7BF0"),
    "light": dict(bg="#FFFFFF", top="#FFFFFF", bottom="#F1F4FA", title="#13306E", text="#1F2A44", muted="#6B7591",
                  track="#E3E8F2", fill="#2F6FE4", border="#D5DCEA"),
    "dark": dict(bg="#171C26", top="#1B2130", bottom="#121722", title="#FFFFFF", text="#D8DEEA", muted="#8C95A8",
                 track="#2A3244", fill="#3D85F7", border="#2E374A"),
}
W_, H_ = 600, 330
PHRASE_SECONDS = 5.5     # how long each line stays up
MIN_SECONDS = 2.5        # the splash stays at least this long, so the first line can be read
KEY = "#010203"            # transparent color for the rounded corners (Windows)


def _windows_dark():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


def palette(style, appearance):
    if style != "appearance":
        return STYLES["blue"]
    a = (appearance or "Light").lower()
    dark = a == "dark" or (a == "system" and _windows_dark())
    return STYLES["dark" if dark else "light"]


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


class Splash:
    def __init__(self, style="blue", appearance="Light", demo=False, icon_dir=None):
        if sys.platform == "win32":               # same DPI mode customtkinter uses, set before any window exists
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass
        self.p = palette(style, appearance)
        self.t0 = time.time()
        self.root = tk.Tk()
        tk._default_root = None                   # the App, created next, must be tkinter's default root
        r = self.root
        r.withdraw()
        r.overrideredirect(True)
        r.title(APP_NAME)
        try:
            r.attributes("-topmost", True)
        except Exception:
            pass
        s = max(1.0, r.winfo_fpixels("1i") / 96.0)
        self.s = s
        w, h = round(W_ * s), round(H_ * s)
        x, y = (r.winfo_screenwidth() - w) // 2, (r.winfo_screenheight() - h) // 3
        r.geometry(f"{w}x{h}+{x}+{y}")
        rounded = sys.platform == "win32"
        if rounded:
            try:
                r.attributes("-transparentcolor", KEY)
            except Exception:
                rounded = False
        c = self.c = tk.Canvas(r, width=w, height=h, highlightthickness=0, bd=0,
                               bg=KEY if rounded else self.p["bottom"])
        c.pack(fill="both", expand=True)
        p = self.p
        rad = round(18 * s) if rounded else 0
        # card: a vertical gradient, one line per pixel row, rounded at the corners
        for yy in range(h):
            col = _mix(p["top"], p["bottom"], yy / max(1, h - 1))
            dy = (rad - yy) if yy < rad else (yy - (h - 1 - rad)) if yy > h - 1 - rad else 0
            inset = rad - (max(0, rad * rad - dy * dy)) ** 0.5 if dy > 0 else 0
            c.create_line(inset, yy, w - inset, yy, fill=col)
        if not rounded:
            c.create_rectangle(0, 0, w - 1, h - 1, outline=p["border"])
        ui = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
        semi = "Segoe UI Semibold" if sys.platform == "win32" else "DejaVu Sans"
        pad = round(36 * s)
        # icon
        self._img = None
        try:
            src = os.path.join(icon_dir, "icon-256.png") if icon_dir else None
            if src and os.path.exists(src):
                img = tk.PhotoImage(master=r, file=src)
                target = 76 * s
                self._img = img.subsample(max(1, round(256 / target)))
                c.create_image(pad, round(44 * s), image=self._img, anchor="nw")
        except Exception:
            self._img = None
        tx = pad + (round(92 * s) if self._img else 0)
        c.create_text(tx, round(54 * s), text=APP_NAME, anchor="nw", fill=p["title"], font=(semi, 21))
        c.create_text(tx, round(92 * s), text=f"Version {APP_VERSION}", anchor="nw", fill=p["muted"], font=(ui, 11))
        badge = "DEMO MODE" if demo else "LIVE MODE"
        bcol = "#F76B15" if demo else "#30A46C"
        bx, by = tx + round(118 * s), round(92 * s)
        bw, bh = round(86 * s), round(20 * s)
        c.create_rectangle(bx, by, bx + bw, by + bh, fill=bcol, outline=bcol)
        c.create_text(bx + bw // 2, by + bh // 2, text=badge, fill="#FFFFFF", font=(semi, 8))
        # phrase, status, bar
        self._phrases = random.sample(PHRASES, len(PHRASES))     # a random one each start; changes every few seconds
        self._phrase_at = time.time()
        self.phrase = c.create_text(pad, round(164 * s), text=self._phrases[0], anchor="nw", fill=p["text"],
                                    font=(ui, 12), width=w - 2 * pad)
        self.status = c.create_text(pad, round(222 * s), text="Starting…", anchor="nw", fill=p["muted"],
                                    font=(ui, 10))
        self.bx0, self.bx1 = pad, w - pad
        by0 = round(248 * s)
        self.by0, self.by1 = by0, by0 + max(4, round(7 * s))
        c.create_rectangle(self.bx0, self.by0, self.bx1, self.by1, fill=p["track"], outline=p["track"])
        self.bar = c.create_rectangle(self.bx0, self.by0, self.bx0, self.by1, fill=p["fill"], outline=p["fill"])
        # copyright
        c.create_text(w // 2, h - round(26 * s), text=COPYRIGHT, fill=p["muted"], font=(ui, 8))
        self.fraction = 0.0
        r.deiconify()
        r.lift()
        self.update()

    def update(self):
        try:
            self.root.update()
        except Exception:
            pass

    def step(self, fraction, status=None):
        """Move the bar to fraction (0–1) and show status ('Preparing Reports…')."""
        try:
            self.fraction = max(self.fraction, min(1.0, fraction))
            x = self.bx0 + (self.bx1 - self.bx0) * self.fraction
            self.c.coords(self.bar, self.bx0, self.by0, x, self.by1)
            if status:
                self.c.itemconfigure(self.status, text=status)
            if time.time() - self._phrase_at > PHRASE_SECONDS and self.fraction < 1.0:
                self._phrase_at = time.time()
                self._phrases.append(self._phrases.pop(0))
                self.c.itemconfigure(self.phrase, text=self._phrases[0])
        except Exception:
            pass
        self.update()

    def close(self, minimum=MIN_SECONDS):
        """Close it, but not before it has been up for `minimum` seconds (so it never just blinks)."""
        self.step(1.0, "Ready")
        left = minimum - (time.time() - self.t0)
        end = time.time() + max(0.0, left)
        while time.time() < end:
            self.update()
            time.sleep(0.02)
        try:
            self.root.destroy()
        except Exception:
            pass
