# How an app answers the rest of the desktop

The search of the desktop asks every installed app, without knowing which ones exist. There are two D-Bus interfaces, at the same name and path:

| | For | Who asks |
|---|---|---|
| [`org.kde.krunner1`](https://invent.kde.org/frameworks/krunner/-/blob/master/src/data/org.kde.krunner1.xml) | finding and opening | Plasma's search (KRunner, the menu), the island |
| `lu.waldrich.App1` | what was used last | the island |

The first one is KDE's, so an app works in Plasma without the rest of Waldrich. An app that nobody asks does nothing: no process, no timer, no message.

To take part, copy `src/answers.h` and `src/answers.cpp` from [Notepad](https://github.com/jvwaldrich0/waldrich-notepad/tree/main/src) and write a `Source` for the app. Notepad (`recent.cpp`) has no service of its own; [Contacts](https://github.com/jvwaldrich0/waldrich-contacts/tree/main/src) (`finder.cpp`) has one.

## The desktop file

`share/krunner/dbusplugins/<app id>.desktop`. Being there is what makes the app known; removing it is all that uninstalling needs. A search that is already running may have to start again to see a new one.

```ini
[Desktop Entry]
Type=Service
Name=Notepad
Comment=The recent files of Notepad, by name
Icon=lu.waldrich.Notepad
X-KDE-PluginInfo-Name=lu.waldrich.Notepad
X-KDE-PluginInfo-EnabledByDefault=true
X-Plasma-API=DBus
X-Plasma-DBusRunner-Service=lu.waldrich.Notepad.Search
X-Plasma-DBusRunner-Path=/runner
X-Plasma-Request-Actions-Once=true
X-Plasma-Runner-Min-Letter-Count=2
X-Waldrich-Recent=true
```

- `Name` is the heading of the results, and the switch in *System Settings → Search → Plasma Search*.
- `X-Plasma-API` is `DBus`, never `DBus2`: that one starts the app before anybody searches.
- The service is a D-Bus name that the bus can start (`share/dbus-1/services`), without `*`.
- `X-Waldrich-Recent=true` only when the app answers `lu.waldrich.App1`. Without the key, it isn't asked.

## org.kde.krunner1

- `Actions() → a(sss)`: id, text, icon. Always the same list; it is asked once. One or two, for what saves opening the window.
- `Match(s query) → a(sssida{sv})`: id, title, icon, kind, relevance, and more:
  - **id**: what `Run` gets back. It stays the same while the thing exists. Never a position in a list.
  - **icon**: a name from the icon theme, usually the app id.
  - **kind**: `50` when the title begins with what was typed, `30` for the rest. Never more: applications and settings come first.
  - **relevance**: from 1 down, in the order of the app.
  - **more**: `subtext`, and `actions` with the ids that this one has (empty for none; without the key KRunner shows all).
- `Run(s id, s action)`: the action is empty to open it. The id can be old or made up: look it up, and do nothing when it isn't there.
- `SetActivationToken(s token)`: just before `Run` on Wayland. Pass it on to the window, or it stays behind.
- `Teardown()`: the search is over. Let go of what was kept for it.

At most **5 results**, and none for fewer than **2 letters**, also when somebody calls without KRunner.

Answer in **100 ms**, the start included, from what is on this computer; never wait for the network or a folder that may be away. KRunner shows the others meanwhile, but the search counts as unfinished until the last one answers, or for 25 seconds. When it can't be fast, answer with an empty list.

## lu.waldrich.App1

- `Recent(i limit) → a(ssssx)`: id, title, subtitle, icon, and when it was used, in seconds since 1970 (`0` when that isn't known). The last one first.

The ids are those of `Match`: `Run(id, "")` opens one. Who asks leaves out the apps that are turned off in *Plasma Search*.

## Privacy

- Never a password, a code or a key, and nothing of what is locked: a closed vault answers with nothing, and isn't asked to open.
- Titles, not contents: the name of a file, not its text. Files aren't opened to answer.
- Nothing is recorded for this. `Recent` is only for what the app already remembers for its own window. What was searched for isn't kept or logged.
- An app that keeps a history has a switch for it. Off, it forgets what there was, and `Match` and `Recent` have none of it.
- Every program of the user can ask, as with any D-Bus service. Don't answer what they shouldn't all see.

## Lifetime

- The bus starts it at the first question. Nothing starts at login for this.
- An app without a service uses its own program in a mode without a window, with a D-Bus name of its own (`<app id>.Search`), so that the window and the answers don't mix. It loads no QML and ends 10 seconds after the last question, or 1 second after `Teardown`.
- What it opened stays open after it ends.
- An app that already has a service answers from there, and goes on living as before.
