# folio: mail, calendar, Claude and Anki in the reMarkable 2 sidebar

*Deutsch: [README.de.md](README.de.md)*

Eight entries in the **original** sidebar: calendar, mail, messages, Claude, Anki, papers, reference, typing. No launcher, no second system, made for
the Type Folio keyboard. You keep writing in reMarkable's own editor. Fonts and icons are taken from the device and are
not part of this repository. **The interface is in German.**

> **At your own risk.** Tested on exactly one device: reMarkable 2, software **3.29.0.153**. On any other version
> everything stays original; after a system update folio has to be reinstalled and often adapted. Back up your documents
> first. Not a product of reMarkable, Anthropic or Anki, and not supported by any of them.

![Calendar](bilder/kalender_quer.png)
![Month view](bilder/monat_quer.png)
![Claude](bilder/claude_quer.png)
![Anki](bilder/anki_quer.png)
![Anki card with image, formula and table](bilder/anki_karte_quer.png)
![Typing practice](bilder/tippen_quer.png)
![Wi-Fi login](bilder/wlan_quer.png)

*Desktop preview with made-up data.*

## What it does

| | |
|---|---|
| **Calendar** | week and month from Home Assistant, search, add events; events cannot be changed or deleted |
| **Mail** | several IMAP accounts in one list; search, read, reply, reply to all, forward and write new mail (S/MIME signed if you like), attach notebooks as PDF or Word and PDFs including handwriting, move to trash, file attachments |
| **Claude** | talk about the notebook you have open or a PDF including highlights and handwriting; it only suggests changes to notebooks, nothing is applied without your yes; search earlier conversations |
| **Anki** | collapsible deck tree, study cards, including images, formulas and tables, bury and suspend, sync with AnkiWeb |
| **Reference** | search free scholarly encyclopedias, with a citation for each article; Wikipedia only as a marked fallback; ask Claude about any article |
| **Look up words** | long press on a word in PDFs, e-books and the folio pages: English, French and Latin to German (FreeDict), Persian to English (Wiktionary), German (DWDS, Wikipedia); Claude on request; save the word as an Anki card. Does not work in scans without a text layer |
| **Messages** | Telegram and others through your own [mp02-gateway](https://github.com/moschle/kuckuck/tree/main/server/mp02-gateway) (Matrix): read chats, view pictures, send text. Without that server the entry stays empty |
| **Typing** | touch typing course for the German and the Persian layout, works offline |
| **Writing Persian** | Persian layout with an on-screen key map, and transliteration to Persian script by Claude; in mail, messages and Claude |
| **Reading PDFs** | links also react to taps just beside them; the page overview can show only pages with notes |
| **Wi-Fi login** | shown only in front of a login page (libraries, Deutsche Bahn): text, fields and buttons without a browser; pages that consist of JavaScript only do not work |
| **PDF beside your text** | open a PDF next to the notebook you are typing in (landscape, new) |
| **Papers** | list of PDFs on your home server, downloaded when needed |
| **Writing** (Mac) | two-way sync between Markdown in an Obsidian folder and notebooks on the device |

folio hides the sidebar entries for filters, favourites, tags, import and trash. The trash is then only reachable through the reMarkable
app. If you do not want that, remove the lines with `visible: false` from `geraet/qmd/folio.qmd`.

Without a network the pages show the last known state; replies and cards wait in a queue.

## How it works

    pages (QML inside xochitl)  →  bote (Go, on the device)  →  zentrale (Python, Home Assistant)

Credentials for mail, Claude and Anki live only in the options of the Home Assistant app. The device only knows the key
to the hub. The interface is described in [VERTRAG.md](VERTRAG.md) (German).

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

**Back to the original:** run `/home/root/folio/ausbauen.sh` on the device. If the interface is not stable after the
start, folio reverts by itself and turns off its autostart.

## Good to know

- Claude uses the API and costs money depending on use. Texts you send go to Anthropic. Folders named "Verwaltung",
  "Verwaltungsunterlagen" and "Unterlagen" are off limits for Claude.
- Away from home it works through [Tailscale](https://tailscale.com): put Home Assistant into your tailnet, then run
  `/home/root/folio/tunnel anmelden HOSTNAME_OF_YOUR_SERVER` once on the device and open the link. Without that the pages work at home only.
- The interface and the keyboard layout are German.
- Only checked in the preview or with sample data so far: sending messages, the shortcuts for Persian, Anki cards with images, and building
  the dictionaries in the Dockerfile.
- Audio in Anki cards is not played, the card shows ♪ instead.
- New notebooks from the sync need a restart of the interface. It only happens after ten minutes without use.

## Donate

folio is free and will stay free. If you like: [Liberapay](https://liberapay.com/moschle) · [Ko-fi](https://ko-fi.com/moschle)

## License

[AGPL-3.0](LICENSE), because the hub uses the [anki](https://github.com/ankitects/anki) package. Third-party parts:
[THIRD_PARTY.md](THIRD_PARTY.md). Built with Claude Code.
