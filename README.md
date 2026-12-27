# folio: mail, calendar, Anki and Claude on the reMarkable 2

*Deutsch: [README.de.md](README.de.md)*

folio adds email, a calendar, Anki flashcards, a dictionary and Claude to the sidebar of the reMarkable 2. It is made for the
Type Folio keyboard and also works with touch. There is no separate launcher, and you keep writing in reMarkable's own editor.

**Before you start:** you need SSH access, [xovi](https://github.com/asivery/xovi) and a Home Assistant server. The interface
and the keyboard layout are German. It has been tested on one reMarkable 2 with software **3.29.0.153**, and nobody else has installed it yet.

<table>
<tr><td width="50%"><img src="bilder/kalender_quer.png" alt="Calendar, week view"><br><sub>Calendar, week view</sub></td><td width="50%"><img src="bilder/monat_quer.png" alt="Calendar, month view"><br><sub>Calendar, month view</sub></td></tr>
<tr><td width="50%"><img src="bilder/anki_quer.png" alt="Anki decks"><br><sub>Anki decks</sub></td><td width="50%"><img src="bilder/anki_karte_quer.png" alt="Anki card with image, formula and table"><br><sub>Anki card with image, formula and table</sub></td></tr>
<tr><td width="50%"><img src="bilder/claude_quer.png" alt="Claude suggests a change to a notebook"><br><sub>Claude suggests a change to a notebook</sub></td><td width="50%"><img src="bilder/tippen_quer.png" alt="Typing practice"><br><sub>Typing practice</sub></td></tr>
</table>

*Desktop preview with made-up data.*

## Features

**Email**
- several IMAP accounts in one list, with search
- read, reply, reply to all, forward and write new mail, signed with S/MIME if you like
- attach notebooks as PDF or Word, and PDFs including your handwriting

**Calendar**
- week and month from Home Assistant, search
- add events
- change and delete them over CalDAV once your calendar server is set in the options; recurring events are left alone

**Anki**
- study your decks on the device and sync with AnkiWeb
- cards with images, formulas and tables; bury and suspend
- keeps working offline, with a supply for 14 days and at most 1500 cards
- no audio, the card shows ♪ instead

**Claude**
- ask about the open notebook or a PDF, including highlights and handwriting
- suggests changes to a notebook and applies them only after you confirm
- uses the paid API, and what you send goes to Anthropic

**Reading and looking things up**
- long press on a word in a PDF or e-book for the dictionary: English, French and Latin to German, Persian to English, German
  definitions; plain scans without a text layer do not work
- optional dictionary on the device, so that lookups also work offline
- save the word as an Anki card
- search free scholarly encyclopedias, with a citation for each article
- links in PDFs react to taps just beside them, and the page overview can show only pages with notes
- open a PDF next to the notebook you are typing in (landscape)

**Writing**
- two-way sync between Markdown files in an Obsidian folder and notebooks on the device (Mac only)
- typeset typed text as a PDF, with Markdown and four fixed styles: essay, letter, manuscript page, proof
- back up notebooks in the folder "Schreiben" to your home server as Markdown every 20 minutes, keeping earlier versions
- type Persian with an on-screen key map, or have Claude turn transliteration into Persian script
- touch typing course for the German and Persian layouts, works offline

**Other**
- a small clock in the header
- Telegram and other chats through your own [Matrix gateway](https://github.com/moschle/kuckuck/tree/main/server/mp02-gateway); without it the entry stays empty
- log in to public Wi-Fi pages such as libraries and Deutsche Bahn, unless they need JavaScript
- list of PDFs on your home server, downloaded when needed

Without a network the pages show the last known state, including the text of your latest mails. Replies and studied cards wait in a queue.

## Requirements

- reMarkable 2 on software 3.29.0.153 with ssh access
- [xovi](https://github.com/asivery/xovi) with
  [qt-resource-rebuilder](https://github.com/asivery/rm-xovi-extensions) in `/home/root/xovi`
- Home Assistant OS on amd64 with access to the folder for local apps (add-ons)
- a computer with Go and openssl; a Mac with Python 3.10 or later for the text sync

## Installation

The device and Mac setup scripts have been run through on a test setup, including rollback, but not yet by anyone else. Read them before you run them.

1. `./einrichten.sh 192.0.2.10` with the address of your Home Assistant. Creates key, certificate and device package.
2. Copy the folder `zentrale` as `remarkable_zentrale` into the folder for local apps, install it in Home Assistant and
   fill in the options: the key from `~/.folio/schluessel`, calendars, accounts.
3. `./aufspielen.sh` installs over USB and adds the entries. Once everything works: `./aufspielen.sh autostart`.
4. For the text sync on the Mac: `mac/einrichten.sh`.
5. Optional, signed replies: `python3 mac/signatur.py certificate.p12`, then enter its password in the app options.
6. Optional, the offline dictionary: download the German Wiktionary extract from
   [kaikki.org](https://kaikki.org/dictionary/downloads/de/), build `zentrale/fremdwoerter.db` as in `zentrale/Dockerfile`, install
   `simplemma` and run `python3 zentrale/werkzeug/taschenwoerterbuch.py de-extract.jsonl.gz woerter.dat`. Copy the file to
   `/home/root/folio/woerter.dat`. Without it, lookups need a network.

**Back to the original:** run `/home/root/folio/ausbauen.sh` on the device. If the interface is not stable after the
start, folio reverts by itself and turns off its autostart.

## Good to know

- **At your own risk.** Back up your documents first. On any other software version nothing changes on the device. After a
  system update folio has to be reinstalled and often adapted.
- folio hides the sidebar entries for filters, favourites, tags, import and trash. The trash is then only reachable through
  the reMarkable app. To keep them, remove the lines with `visible: false` from `geraet/qmd/folio.qmd`.
- Folders named "Verwaltung", "Verwaltungsunterlagen" and "Unterlagen" are off limits for Claude.
- Away from home it works through [Tailscale](https://tailscale.com): put Home Assistant into your tailnet, then run
  `/home/root/folio/tunnel anmelden HOSTNAME_OF_YOUR_SERVER` once on the device and open the link.
- New notebooks from the Obsidian sync need a restart of the interface. It only happens after ten minutes without use.
- Only checked in the preview or with sample data so far: sending chat messages, the shortcuts for Persian, Anki cards with
  images, and building the dictionaries in the Dockerfile.

## How it works

    pages (QML inside xochitl)  →  bote (Go, on the device)  →  zentrale (Python, Home Assistant)

Passwords and keys for mail, Claude and Anki are stored in the options of the Home Assistant app. The device only knows the
key to the server. Fonts and icons are taken from the device and are not part of this repository. The interface between the parts
is described in [VERTRAG.md](VERTRAG.md) (German).

## Feedback

If you try it, please open an [issue](https://github.com/moschle/remarkable-folio/issues), even if it just works. It would also help to know whether you need an English interface.

## Donate

folio is free and will stay free. If you like: [Liberapay](https://liberapay.com/moschle) · [Ko-fi](https://ko-fi.com/moschle)

## License

[AGPL-3.0](LICENSE), because the hub uses the [anki](https://github.com/ankitects/anki) package. Third-party parts:
[THIRD_PARTY.md](THIRD_PARTY.md). Built with Claude Code.
Not a product of reMarkable, Anthropic or Anki, and not supported by any of them.
