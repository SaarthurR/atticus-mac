<p align="center"><img src="docs/banner.png" alt="Atticus. Your whole Mac, one sentence away." width="100%"></p>

<p align="center">
  Hold <kbd>⌃ control</kbd> <kbd>⌥ option</kbd> <kbd>space</kbd>, say what you need, let go.<br>
  Atticus moves your windows, finds your files, reads your screen and gets it done.
</p>

<p align="center">
  <b>🧠 Learns as you use it</b> &nbsp;·&nbsp; <b>⚡ Fast</b> &nbsp;·&nbsp; <b>🔑 No API key</b> &nbsp;·&nbsp; <b>🆓 Free and open source</b>
</p>

https://github.com/user-attachments/assets/6d029e3c-089f-4358-a373-18316d65d624

<br>

## 🎯 Circle it. Ask about it.

<img src="docs/circle.gif" width="100%" alt="Circling part of a photo and asking what it is">

*"What is this?"* Hold the shortcut, circle anything on your screen and ask. Atticus looks at what you circled and answers.
Works on photos, pages, code, anything you can see.

<br>

## 🛠️ And it does the work

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/arrange.gif" width="100%" alt="Spotify moves left and Chrome right">
      <h3>Arrange windows</h3>
      <i>"Spotify on the left, Chrome on the right."</i><br>
      Atticus moves and sizes your windows in one go.
    </td>
    <td width="50%" valign="top">
      <img src="docs/pdf.gif" width="100%" alt="Three photos become one PDF">
      <h3>Hand off a job</h3>
      <i>"Turn these photos into one PDF."</i><br>
      An agent does the whole job in the background and hands you the file.
    </td>
  </tr>
</table>

## 📦 Install

```
curl -fsSL https://raw.githubusercontent.com/SaarthurR/atticus-mac/main/install.sh | bash
```

Needs **macOS 26** and an AI client: Claude Code on a Claude plan, Codex on a ChatGPT plan, Devin, Pi or a local model. Nix: `nix run github:SaarthurR/atticus-mac` (Nix installations show this update path in Settings). More in the [install guide](docs/GUIDE.md#install).

## 🗣️ Just ask

| You say | Atticus |
|---|---|
| *"Code on my big screen, Chrome and Terminal on the laptop."* | Arranges three windows across two displays. |
| *"Open Spotify."* · *"Open Gmail."* · *"Terminal on the left."* | Runs instantly, with no AI at all. |
| *"What's 16 times 5?"* | Answers instantly, with no AI at all. |
| *"Play Blinding Lights by The Weeknd."* | Starts it in Spotify in about a second. |
| *"Find my notes about the Tokyo trip."* | Searches your files by what's inside them. |
| *"What's wrong with this code?"* | Looks at your screen and answers in a line. |
| *"Make this friendlier."* (with text highlighted) | Rewrites it in place. Return swaps it in. |
| *"Move my dentist appointment to 4."* | Shows the change on a card. Adding is immediate; moving or deleting asks first. |
| *"Find me a desk lamp under $30 on Amazon."* | Works in Chrome behind your apps. |
| *"Where do I turn on Night Shift?"* | Points at the exact spot on your screen. |
| *"When I say focus mode, close Slack and open my to-do list."* | Remembers it, even said as a full sentence. Next time, two words do it all. |

## ✨ What it does

- 🧠 **Learns shortcuts quietly.** Ask once and it works out the steps. Ask again and it runs in a blink, with no AI. Actions start and talk back faster than before.
- 🧩 **Remembers you and the conversation.** Settings → Memory shows what it knows about you as a list or a Brain map: explore how details connect, edit one, or forget it. You can pause or switch models without losing your place.
- 💬 **Reopen a chat.** Click the history icon beside minimize to continue one of your last four conversations or start a new chat. Find older conversations in **Agents → Chats**.
- 🌊 **Talk hands-free.** Click the wave to start a conversation. On the built-in mic, speak during a reply to interrupt. Mute your mic, toggle **Read answers aloud**, or end Talk below the chat.
- 🗣️ **Choose how Atticus hears you.** Parakeet v3 is the recommended default for local speech recognition. You can still choose Whisper in Settings.
- 🎙️ **See what Atticus hears.** As you talk, words shimmer while Atticus checks them and brighten when confirmed.
- 👀 **Sees your screen.** Ask about anything on it. Point or circle with your mouse while you hold the shortcut, or use **Point at your screen** to mark a spot first.
- ✏️ **Teaches and draws.** "Teach me…" points at each spot, one step at a time. "Explain this and draw it" builds a labeled sketch step by step as it talks, with Back and Next. An idea with nothing on screen (a cell, a gear) is drawn on its own card, and Play again replays it. Marks stay on what they point at when you scroll the page or move the window.
- 🎚️ **Picks the right model.** Easy asks go to a quick model; harder ones go to a stronger one. On Codex, pick its model and how hard it thinks. Change it in Settings → Intelligence.
- 📝 **Rewrite anywhere.** Highlight text in any app and say how to change it, or pick Fix, Shorter, Friendlier, Professional or Translate (⌘1–⌘5). The new text shows in about a second with the changes marked. Return swaps it in; Undo puts it back.
- 🎙️ **Dictate anywhere.** Hold fn, talk, let go. Your words land in any text field, cleaned up. One switch in Settings turns it off.
- 🫧 **Stays out of the way.** A minimized answer box shrinks to a small circle. To keep the bar with more info, turn on **More info when minimized** in Settings → Box & Display.
- 🙌 **Hands-free.** Turn on the wake word and just say "Atticus".
- 🤖 **Background agents.** Big jobs run behind your apps while you keep working.
- 📞 **Meeting Copilot.** On by default. Answers and notes during calls, saved on your Mac. Press ⌘↩ any time for what to say next.
- ⏰ **Watch and routines.** "Tell me when Codex is done." "Every weekday at 8, summarize my calendar."
- 🔑 **Your plan, no API key.** Runs on Claude, Codex (ChatGPT), Devin, Pi or a [local model](docs/GUIDE.md#use-a-local-model).
- 🛡️ **Private and safe.** Your voice stays on your Mac. Deletes, sends and purchases ask first.

Every feature in detail: **[the guide](docs/GUIDE.md)**.

Atticus is available in English, Italian, Spanish, French, German and Simplified Chinese. Choose a language under **Settings → General**, or use **Automatic** to follow your Mac’s preferred language. See [speech language options](docs/GUIDE.md#speech-languages).

> 🪟 **On Windows?** [@FindlayHi](https://github.com/FindlayHi) built **[Atticus for Windows](https://github.com/FindlayHi/atticus-windows)**.

## 🔒 Privacy

Speech is turned into text on your Mac, and audio never leaves it. Anonymous usage counts send a random ID and feature names, never your words, files or screen. Turn them off in Settings → Account & Access. [Full details](docs/GUIDE.md#anonymous-usage).

## 🤝 Contributing

Clone the repo and run `./build.sh` after each change. [How changes are checked and released](docs/DEVELOPING.md). Tests: `python3 atticus.py --selftest` and `python3 -m unittest discover -s tests -v`, with a scratch `ATTICUS_DIR`. Keep personal settings, credentials and runtime state out of commits.

- `Atticus.swift`: the app (hotkey, speech, overlay)
- `atticus.py`: the brain (fast commands, system prompt, helpers)
- `ui/`: the overlay, setup and Settings pages

## 📄 License

MIT. See `LICENSE`. Third-party licenses are in `licenses/`. `ui/orbs.js` is from [thinking-orbs](https://github.com/Jakubantalik/thinking-orbs) (MIT, Jakub Antalik). Film music: [Horizon](https://www.free-stock-music.com/punch-deck-horizon.html) by Punch Deck ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)), edited for the film. Hands ideas adapted from [Plip](https://github.com/hussainn7/plip-oss) (MIT) and [Cua Driver](https://github.com/trycua/cua) (MIT).

<p align="center">☕ Atticus is free. If it saves you time, <a href="https://ko-fi.com/saarthr">leave a tip</a>.</p>
