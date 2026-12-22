# folio: mail, calendar, Claude and Anki in the reMarkable 2 sidebar

*Deutsch: [README.de.md](README.de.md)*

Five entries in the **original** sidebar: calendar, mail, Claude, Anki, papers. No launcher, no second system, made for
the Type Folio keyboard. You keep writing in reMarkable's own editor. Fonts and icons are taken from the device and are
not part of this repository. **The interface is in German.**

> **At your own risk.** Tested on exactly one device: reMarkable 2, software **3.29.0.153**. On any other version
> everything stays original; after a system update folio has to be reinstalled and often adapted. Back up your documents
> first. Not a product of reMarkable, Anthropic or Anki, and not supported by any of them.

![Calendar](bilder/kalender_quer.png)
![Claude](bilder/claude_quer.png)
![Anki](bilder/anki_quer.png)
![Wi-Fi login](bilder/wlan_quer.png)

*Desktop preview with made-up data.*

## What it does

| | |
|---|---|
| **Calendar** | your week from Home Assistant, add events |
| **Mail** | several IMAP accounts in one list; read, reply (S/MIME signed if you like), move to trash, file attachments |
| **Claude** | talk about the notebook you have open; it only suggests changes, nothing is applied without your yes |
| **Anki** | collapsible deck tree, study cards, sync with AnkiWeb |
| **Wi-Fi login** | shown only in front of a login page (libraries, Deutsche Bahn): text, fields and buttons without a browser; pages that consist of JavaScript only do not work |
| **PDF beside your text** | open a PDF next to the notebook you are typing in (landscape, new) |
| **Papers** | list of PDFs on your home server, downloaded when needed |
| **Writing** (Mac) | two-way sync between Markdown in an Obsidian folder and notebooks on the device |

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
- Mail, calendar, Claude and Anki need your home network: the hub is not reachable from outside unless you set that up.
- New notebooks from the sync need a restart of the interface. It only happens after ten minutes without use.

## Donate

folio is free and will stay free. If you like: [Liberapay](https://liberapay.com/moschle) · [Ko-fi](https://ko-fi.com/moschle)

## License

[AGPL-3.0](LICENSE), because the hub uses the [anki](https://github.com/ankitects/anki) package. Third-party parts:
[THIRD_PARTY.md](THIRD_PARTY.md). Built with Claude Code.
