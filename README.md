# Calíope

**Calíope** (named after the muse of epic poetry) is a roleplay app that runs entirely on your PC. There are no token
limits and no subscription, and your stories never leave your computer.

Inside Calíope:
- the game master is **the Aedo**, the singer of the Homeric epics
- the chapters of a story are **Cantos**
- the AI that helps you write stories and cards is **the Muse**

Current version: **3.22.2**. What each version brought: [CHANGELOG.md](CHANGELOG.md).

**Beta testers:** start with [BETA-TESTERS.md](BETA-TESTERS.md): install, update, play and report bugs.

> **3.0 removed the tabletop (D&D) mode**: the 5e sheets and Library, combat and battle maps, the Bestiary, adventure
> import and companions. Roleplay card mechanics stay (fight EXP, resources, powers, shop, board, ranking, Arsenal).
> Old games still open, and your saves are copied to `backend/data/backups/before-3.0.db` the first time 3.0 starts.

---

## Contents
1. [Quick start](#1-quick-start)
2. [The AI model](#2-the-ai-model)
3. [Playing a game](#3-playing-a-game)
4. [Cards](#4-cards)
5. [The Muse](#5-the-muse)
6. [Pictures, music and voice](#6-pictures-music-and-voice)
7. [How the Aedo remembers](#7-how-the-aedo-remembers)
8. [Rulebooks and skills](#8-rulebooks-and-skills)
9. [Your data, backups and privacy](#9-your-data-backups-and-privacy)
10. [The Windows program (Caliope.exe)](#10-the-windows-program-caliopeexe)
11. [Settings worth knowing](#11-settings-worth-knowing)
12. [Troubleshooting](#12-troubleshooting)
13. [For developers](#13-for-developers)

---

## 1. Quick start

**You need this once:**
- [Python 3.12](https://www.python.org/) (tick "Add Python to PATH"), or run `py install 3.12` in PowerShell
- [Node.js LTS](https://nodejs.org/), used only to build the interface

**Every time you play:** double-click **`Play.bat`**. It:
1. installs the Python packages the first time (and again only when they change)
2. builds the interface when it is missing or its code changed
3. starts the app and Calíope's own AI engine (the model loads in the background)
4. opens Calíope in **its own window**: a real app window (it uses Windows' built-in WebView2). If that can't start, it uses an Edge window without tabs or address bar instead

**The desktop shortcut** (and the Start menu one) starts Calíope through `Caliope.vbs`: no black window at all, on the
screen or in the taskbar. A small **loading screen** with Calíope's icon and a progress bar shows what is happening (first
setup, an interface update, starting the engine) and closes when the game window opens. If something goes wrong, the loading
screen shows the reason, with a button to open the log (`backend\data\caliope.log`). Shortcuts made by older versions are
updated by themselves. Double-clicking `Play.bat` still works, with the black window, which is handy to see what happens.
The game window opens **maximized**; **F11** switches full screen. **Closing the game window stops everything.** Run `Play.bat --shortcut` to make the shortcuts again.

Options: `Play.bat --no-browser`.

The first time, a short **tour** shows the main functions (skip it any time; Settings > *Show the tour again*). Its first step lets you pick the language: **English** or **Português (Brasil)**, for the menus and the stories. It ends by offering to get **Stheno 8B**.

Before your first game, give it a model ([section 2](#2-the-ai-model)).

---

## 2. The AI model

Calíope works with a local roleplay model. On an 8 GB graphics card (such as the RX 580), a good choice is
**L3-8B-Stheno-v3.2** in **Q4_K_M** or **Q4_K_S** (about 5 GB).

**Which model fits your PC?** 🧠 Models > *Find more* shows **Your PC** (graphics card, its memory, RAM) and the roleplay model that fits best, with the file size to pick and a **🔍 Find it** button. If it can't read your PC, ask any AI assistant: "My PC has <graphics card> and <RAM>. What is the best GGUF roleplay model for it?"

### Calíope's own engine
Calíope runs the model itself (llama.cpp's official Vulkan build, which works on AMD cards). No other program is needed, and LM Studio is never opened.
1. Sidebar → **🧠 Models**.
2. Get a model:
   - *Find more*: search Hugging Face. Each file size has a note on quality and on whether it fits 8 GB. Downloads go to Calíope's own folder (`backend\data\models`), resume after a pause, and are checked against Hugging Face's checksums.
   - *Browse this PC*: use a `.gguf` file you already have in another folder, without downloading it again. **Browse…** opens Windows' file picker, or you can paste a folder's address.
3. *My models* → **Load**. The first time, the engine itself (about 30 MB) is downloaded first and the model loads right after. Optionally, **Use for memory** on a small embedding model (e.g. `nomic-embed-text`) for memory search by meaning.

The engine starts with the app and stops when you close it. A model that was used from LM Studio's folder (older versions) is copied into Calíope's folder by itself, in the background, and used from there on the next start.

**Why replies start fast:** the engine keeps two memory slots. One holds only the story, so its long, unchanged beginning (card, world, characters, the older messages) stays read between turns, and each reply only reads what is new. The other slot runs the helpers: the tracker, summaries, and the Aedo's answers outside the story. Calíope also reads the story ahead while you read and type (right after each reply, and when you open a game), and the oldest messages leave the window a few rounds at a time instead of one per turn, so the part already read stays valid. The two slots use about 1 GB more video memory; when a card can't hold that, the engine starts lighter by itself (one slot, then part of the model on the processor).
- If loading fails with "out of memory", lower the **Context window** to 6144 or set **GPU layers** to about 28 in Settings.

### Speed
- **The first word.** The engine reads a game's beginning while you read the last reply, so your next message usually
  starts being answered in a few seconds. On a longer read a bar shows how far it is (**Reading the story… 60%**).
- **Opening a game.** What the engine read of a card is saved to disk and loaded back (**Settings › AI engine › Fast
  game opening**, a few hundred MB for each of the last three games): seconds instead of about a minute.
- **Under each reply**, **📏 Prompt** lists what the model was given, block by block.
- Measured on an RX 580 8 GB with Stheno 8B Q4 and a long card: about 2.7 s to start a normal reply, writing about
  14 tokens a second; after each reply the app still works for about half a minute (tracking and reading ahead).

### Online services
Settings > *API key* also works with services that speak the same language (OpenRouter, for example): put their address in *Server address* and your key in *API key*. Remember that they see your story, charge per use, and may refuse dark scenes.

---

## 3. Playing a game

### Starting
Calíope opens on the **🏠 Main menu** (Settings › *Continue from the last played card* opens your last game instead): all your cards as tiles with their pictures, **▶ Play**, **✎ Edit**, **＋ New card**
and **⤒ Import a card**. The 🏠 button at the top of the left column brings you back to it from a game.

1. **▶ Play** on a card (or **＋ New game** → pick a card). 👥 shows its characters with picture, name and role.
2. If the card has several starts, choose one in **Choose your start** (for example, the default start or another route).
3. **Who are you?**
   - Cards with their own sheet show it right on this screen: Tier, Affiliation, Attributes 1–10, and each Stat as a grade plus its EXP bar (*0 / 100 EXP*). When the card has [stats and levels](#stats-and-levels), you pick these from lists instead of typing. **What the card asks for** shows the card's creation rules. The story starts with your sheet ready and does not ask again. A tier you leave on *—* is saved as **none** (the Aedo reads that you don't have it), and so is a field whose hint allows it (a title written as *Title, or none*); what is *none* changes only when the story gives it. The card's fight counters (battles today, total…) are not asked here: they show in the Sheet tab once you fight. As you play, the EXP the card gives (after a spar, a battle…) fills each bar, and a full bar raises that stat's grade one step (C- → C → C+…). Everything lives in the **Sheet** tab, where **✎ Edit the values** opens the same form.
   - **Cards with their own sheet** (like Black Sheep's mech): the start screen shows the card's stats (Pilot Level, XP, Credits, Tier, Integrity…) and its **loadout**: one dropdown per slot with the parts from the card's catalogue (cost, weight, modifiers, 🔒 level lock). The app refuses a part that breaks the point budget or the level lock and says why, and works out the totals: points used/budget, the net modifiers (Handling, Melee…), speed from the number of Heavy parts, and derived maximums (Integrity = 20 + 2 × Endurance). A choice can offer something only one start has (say, a *Specialty*: *Smuggler* on the night route), and a number can be left off this screen so everyone begins at its starting value (the Academy year). In play the same sheet is in the **Sheet** tab, the Aedo sees its real numbers every turn, and XP, damage and credits the story gives are applied by the app (XP raises the level by itself).
   - **Your picture** (optional, next to the name): **📁 From this PC** (or click the picture) or **🔗 Link**. It shows big at the top of your **Sheet** tab (and small beside your messages).
   - **Your skills** (role-play cards): your special abilities, each with a name, what it does and its limits, and a cost if the card has resources (Mana…). The Aedo always sees them and follows what you wrote. In the story, just name one (*"I use my Soul Forge"*): the app pays its cost (or says you are too drained) and tells the Aedo it happens as described. They are in the Sheet tab under **Skills and powers**, with **Use** and **✎ Edit skills**. A card's *Skills* field lists them by itself.
   - **The whole character is made here**, on every card: *Start the story* stays off until name, background, looks, personality and the card's sheet are filled (**Still to fill** names what is missing). What may stay open: a tier on *—*, a field that allows *none*, and your skills. A card writes a field's starting value as *[State=Healthy]*.
   - **✨ Fill the empty fields** suggests a background, looks and personality.
   - **Your world additions**: lore of your own (a great house, a home village, a secret order). It is canon in this game, even where the card says otherwise.
   - **🎭 Personas**: pick one of your saved characters to fill this screen, or **💾 Save as persona** to reuse this one in other games (name, background, looks, personality, world additions, the card's sheet and your skills). On another card, only sheet fields with the same name are filled.

### How to write
| You write | Meaning |
|---|---|
| `"Hello there."` | Your character speaks |
| `*I draw my sword*` | Your character acts |
| `'He is lying.'` | Your character thinks. Only the Aedo knows (characters never do) and may give subtle hints. |
| `/how much gold do I have?` | A question to the Aedo outside the story. He answers in a dashed box, plainly and without narrating; the question and answer are kept in the chat but not in the story he plays (`/what was my background?` gives your sheet back, for example) |
| `/roll 1d20+3` | Dice, rolled by the app (`adv`, `dis`, `4d6kh3` work too) |
| `/wait 3 days`, `/wait until morning` | Time passes, only when you choose |
| no marks | The Aedo decides |

Under the text box, **✍ Free · 🗣 Speak · ✋ Act · 💭 Think · 🗨 Ask the Aedo** pick how the whole message is sent (Free = the marks above, as you type them). Each mode says who hears it. A message that starts with `mestre,`, `GM,` or `Aedo,` is also a question to the Aedo.

Every card follows one rule from the app: the narrator and the characters never speak, act, think or decide for your character. The story's language is repeated next to every message, so the characters answer in it too.

The message box checks your spelling as you type (red underline; right-click for suggestions), in the story's language. **✨** beside the send button corrects spelling and grammar of your message with the AI, keeping your words and marks (**↶** undoes it).

### Under the replies
- **Continue ▸**: keeps writing the same reply. **↻ Regenerate**: writes it again.
- **↶ Undo**, **edit** or **re-send** a message, and **⏪ rewind** to any point. Sheet, money, HP, dice and the clock go back too.
- **⑂ Save point**: a new game from that moment; the original is not changed.
- **🎲 roll buttons** appear when the Aedo asks for a check ("DEX (Stealth), DC 13"). The app adds your sheet's bonus and rolls.
- **🛒 buy buttons** appear for prices in a reply. The app checks your money and puts the item in your bag.
- **🔊** reads the reply aloud (needs a voice, [section 6](#6-pictures-music-and-voice)).
- **🖼** paints the scene; **📌** keeps a picture in the map bag.

### Who is in the scene

The line **In the scene** above the message box shows who is there. The app keeps it itself, from the story (English and Portuguese):

- **Enters:** you speak to the person (greet, ask, call by name), or they act or speak in the reply. Only being mentioned does not count.
- **Leaves:** the story says they left or said goodbye. When you move to another of the card's places, everyone stays behind except who you take ("I go to the library with Vesna"); a time skip empties the scene.
- **You decide:** ✕ takes someone out (they stay out until the place changes or time skips), **+** puts someone in. Undo, rewind and re-send restore the list.

The model is told only about the people there: how each one treats you, the last thing between you, and a short profile for those it does not already know. Who you called answers; otherwise who spoke last. Free text can be read wrong, which is why the line is there to correct. Switch it off in Settings (**Scene director**); cards with a single character do not use it.

**Goal and schedule** (card editor, under each character, both optional): the goal is a short sentence the model is told while they are in the scene. A schedule line says "days + parts of the day → place", with an optional "from day N"; the first line that matches wins. The schedule brings people in only when you arrive at a place, when time skips or when the part of the day changes, at most one new person a turn; whoever came by schedule and you never spoke to leaves when the part of the day changes. It needs the card's places (days and parts need its calendar), is off while a planned opening scene runs, and reaches games already started with the card's ⟳ update.

### The screen
- **The rail** on the left: Home, Continue, Games, Saves (your games slide out in a drawer), New, Muse, Models, Theme,
  Settings. The dot at the bottom shows if the model is online.
- **Top bar**: the game and its card, and a chip with the day, time and weather (📅).
- Bigger tabs, buttons and text, in both themes (dark with violet, light with orange).

### At the top of the chat
- **📜 Recap**: "Previously, in…", the latest rounds as they were written, only when you ask and never added to the story.
- **↺ Restart** (also ↺ next to the game in the left list): the same card from its opening, with the same character at full HP; the story, items, gold, fights and scenes start over. Keep the old run (renamed *… (old run)*) or delete it.
- **⟳ Update from the card** (⟳ next to the game in the left list): after you edit a card, a game already running takes its new version: new characters join (not met yet), lore, rules, calendar and the card's sheet arrive. The story, relationships, notes, gold and your sheet's values stay, and characters the story has changed keep their changes. A character the card moved to another route is put aside if you haven't met them.
- **🎵 Music**, **🔍 search** (Ctrl+F), **⤓ export** to Markdown.
- **Aa**: text size, wider column, compact mode, story colours (grey narration, bright speech, coloured thoughts), character picture size, follow the text as it is written.
- The **date and hour** of the story.

### The home screen
Four doors: **Games** (your cards: play, edit, create, import, export), **Rules** (rule sets and rulebooks),
**Calíope settings** (Skills, Models, Settings, Music, the guided tour) and **The Muse**. *Continue* takes you back to
your last game.

### The side panel
Six tabs. Drag the panel's edge to resize it; the small **‹ ›** bubbles on the chat's edges hide the games list or the
panel, giving the story the whole window.
- **Sheet**: your picture and name, the card's own values (Tier, Body and Mana grades…), resource bars, powers with
  **Use**, rests, and **About you** (looks, personality, background, wishes). A card can also keep a ready sheet here
  (Pathfinder 2e, Tormenta20, Vampire V5, Call of Cthulhu 7e, magic academy, slice of life, or your own): fields such
  as Sanity or Spell slots change when the story changes them. At the bottom, folded: **Bag** (items, quests, Pay) on
  cards that use it, and **Dice**.
- **People**: everyone you have met, with relationships from −100 to +100. Characters count as met only when they actually interact with you.
  **Reputation is a system:** the app reads in your message (or, with *Track by code* off, the tracker names) what you did to someone (defended, helped, kept a
  promise, gift, kind words… or rude, mocked, caught lying, stole, attacked, betrayed); the app gives the value, the same
  every time (defending someone +12, saving a life +25, betraying −30). Doing the same thing to the same person counts
  half as much each time (compliments can't be farmed), and every change is capped by *Biggest relationship change per
  reply*. Each level has fixed effects the characters follow: **mortal enemy** works against you; **hostile** refuses
  help; **distrustful** helps only for a price; **neutral** is polite; **friendly** does small favours and shares
  rumours; **close** shares their own secrets and takes risks for you; **deeply bonded** would sacrifice for you. Open a
  character to see what their level means and the last few reasons it changed.
  - **Notes** under each character: yours (what you think of them, a promise, a debt), plus the Aedo's own, marked ✒, which he adds after important moments ("promised to train the player at dawn"). The Aedo keeps them in mind whenever that character is in the scene; edit or delete any line.
- **Journal**: Cantos, the story so far, remembered facts.
- **World**: the calendar and appointments, known places, the 🎒 map bag of kept pictures, your world additions.
- **Arsenal** (role-play cards): named techniques and spells.
- **Notes**: the pinned memory box (*Remember this*), story facts you fixed, your private notes.

### Cantos (chapters)
Journal → **Close this Canto** at a natural break. The app writes a short chronicle from what was said (one line per round; the chapter is named after the place and who was in it, and you can rename it), a divider marks the new Canto in the
chat, and the chronicles of past Cantos stay in what the Aedo always knows. Rewinding into a closed Canto opens it again.

### Time and the calendar
Each card can have its own calendar (card editor > Calendar). **The app keeps the clock, not the AI.**
- Scenes move the clock by minutes or hours. **Days pass only when you choose** (`/wait`, or "I sleep until morning").
- Appointments ("the festival is on Sunday") land on the exact day.
- The weather comes from the season and the card's climate (**Rainy**: four seasons, but rain, drizzle and fog much more often).

### Resources and powers
Card editor > **Resources and powers**: pools (Mana, Aura, Stamina…) with maximum, colour and refill (short rest, night, new day), and powers that spend them.
- The Sheet tab has **Use** buttons; the app pays the cost and rolls.
- When the story spends a resource without a button ("you pour your aura into the barrier"), the tracker subtracts it.

---

## 4. Cards

A card is a world to play: its rules, setting, characters and opening.
- **Roleplay** cards are simple and fast: characters, relationships, conversation.

The AI's role:
- **Aedo · open world**: invents places and people as you go.
- **Aedo · preset cast**: runs the characters you define.
- **One character**: the AI plays a single character; the story is about your relationship.

### Making and editing cards
- **＋ New game → ✎** on a card opens the editor. **✨ Write with AI** drafts the teaser, world, rules, tone or opening from the rest of the card.
- **✨ Generate from an idea** drafts a whole card. The [Muse](#5-the-muse) goes further.
- **Characters**: description, personality, speech style, looks, pictures and moods.
  - Each character opens and closes on its own (closed, it shows the name); **Expand all** and **Collapse all** do the whole cast. A card with more than 3 characters opens closed.
  - Inside, four parts: **Profile**, **Looks**, **Attributes** and **Pictures and routine**.
  - **Attributes**: the character's own values for the card's stats (those under *Stats and levels*). They are not sent to the AI; only the fight rules use them (Challenging and Dice styles), and they win over what the description says. **✨ Fill with AI** suggests the empty ones from the character's sheet; check them and **Save card**. A game already fighting that character keeps the values it first read.
  - **✨ Fill looks, personality and speech from the card**: the AI reads what the card says about each character and writes their empty boxes. What the card says is used as it is; what it doesn't say is invented **once** to fit the character. It's saved in the card, so the character stays the same in every game, and it's also written into games already using the card. Edit anything afterwards here or in the People tab.
- **Places**: locations with a fixed picture (⬆ from your PC or a link), plus other names and a short description. When the story arrives at a place, its picture appears above the reply at once (nothing is painted) and goes in the map bag. The Aedo learns the places' names. Type `/places` (answered by the app, no AI) or open the World tab to see them, where you are and who the schedules put there; **Go** writes "I walk to the …" in your message box. A place marked **Hidden** shows there only after the story names it.

The editor has six folding sections: **Essential** (name, who the AI plays, world, tone, opening), **Characters**,
**World** (facts, ties, secrets, places, lorebook, calendar, powers), **Scenes and routes**,
**[Stats and levels](#stats-and-levels)** (with the combat settings), **Advanced**.

### Importing and sharing
- **Import a card** reads Character Card V2 JSON files (the SillyTavern format), the lorebook included, and **.caliope** files.
  - Lorebook entries reach the Aedo only when their keywords come up, so 30+ characters don't fill the prompt.
  - Characters listed in the lorebook become people with portraits.
- **📦** in the card list saves a **.caliope** file: the card **with all its pictures**, to share without GitHub or the cloud.
- **⤓** saves a standard JSON card (pictures stay as links).

### Starts (routes)
A card can be entered in different ways. In the card editor, under *Opening message*, **Starts** can each have:
- their own opening
- **how the world is on this route** (the Aedo reads it every turn)
- **who the story starts with**: everyone else is met in the story
- **fixed scenes**, played one per reply in order and adapted to what you do (separate them with a line of `---`)

The **default start** (the card's own opening message) can have all of this too: open it at the top of the Starts list to give it a name for the start screen, its framing, its characters and its fixed scenes (say, a second route that begins on enrolment day).

A character in the card's list can be set to **Appears in: <a start> only**: they exist only in games begun from that start (the night school's students never walk into the academy route).

**Fixed scenes** reach the Aedo one short step at a time (about 120 tokens per reply). The app, not the model, chooses
what fits your character. In a scene, each mark on its own line:
- `[if Affiliation: Magic | Mage]` … `[else]` … `[end]` — the field is any field of your sheet (`class`, `Origin`…),
  several split by commas, or `any`. `[if not …]` also works.
- `[if rel Odile: >=50]` … `[end]` in a lorebook entry — opens only when that character's relationship with you reaches
  the number, so a secret is not sent to the Aedo before then.
- `[one of]` … `[end]` — one option per line, each may start with its own `[if …]`; the app picks one and keeps it.
- `---` — ends a step here.


### What a card file may add
These come from the card's own data and are edited in the card editor under **Commands, endings and cover** and, for each start, under **Scenes and routes**:
- **`/` commands** (`commands`): type `/` in the chat to see them. A prompt written as `[OOC: …]` is answered outside the story.
- **Endings** (`endings`): name, rarity, from which turn, condition, epilogue, hint, picture. Every 5th turn the app first checks by itself what it can (turn, sheet values `needs`, `affinity`, words in the story `cues`) and only then asks the AI whether it happened; a yes needs a quote from the story.
- **Per start** (`guide`, `suggestions`, `values`, `hour`): a Play Guide only you see, replies you can start from, the sheet's starting values, and the hour the story begins (0 to 23; an hour before the calendar's own means the next day).
- **A character who arrives later** (`from_day` on a character): they are not put in any scene before that story day, unless the start begins with them. `only_if` ("FIELD: word" or "not FIELD: word", a field of the player's sheet) keeps a character out of every scene while it does not hold, for example until a bond is made.
- **A cover** (`cover`) for the card list.

So that code does what is countable and the AI only interprets, a card file may also use:
- `[if FIELD: word] … [else] … [end]` (also `[if FIELD: >=60]`) in lorebook entries and card instructions: the app sends only what applies to the sheet now.
- A command with `answer` instead of `prompt`: the app replies by itself, without the AI (`{sheet}`, `{levels}`, `{relationships}`, `{date}`, `{commands}`).
- `field_rules`: a sheet field that changes once (`start`): the AI is asked about it only while it has not changed and one of the `cues` appears; `min` sets floors for other values once it has.
  With `turns` (`to`, `day`, `words`, `player`, `near`, `else`, `note`, `also`: other words that mean one of the values) the app changes the field itself: on that story day when the reply tells it (`words`) or your message does it (`player`, never as a wish, a refusal, a question or speech), and in any case once the day is over. When your message does it, the new value is chosen **before** the reply is written and the AI is told it (`note`, with `{value}`, `{field}`, `{player}`), so the story and the sheet agree.
- `features.dice: false`: the Aedo is not told to ask for dice rolls.
- With the calendar on, `[if date: Monday]` or `[if date: morning]` works too (a weekly timetable). `field_rules` and `features.dice` are only in the card file.

### Facts, secrets and the ending
In the card editor, **Facts, secrets and the ending** (all optional):
- **Known from the start:** what the player's character already knows. Anything else must be found out in play.
- **Fixed facts:** always true, never contradicted (who is alive, who hired the player, how characters look).
- **Secrets:** discovered only through play. Characters refuse, lie or truly don't know; the Aedo never hands them out when asked outside the story, and doesn't invent sudden events to dodge the question.
- **Story length** and **It ends when…:** the Aedo moves the story toward the ending and closes it with THE END. The chat then offers **📜 Write the epilogue** (what became of everyone, and the story in brief).

On the **Sheet** tab, **✨ Wishes for the story** takes your soft hints ("Runa and I could go from rivals to lovers"). The Aedo creates chances for them when the story allows, without forcing them or bending the plot.

**Family and ties** (one per line, `Name + Other name: what they are to each other`): only the ties of whoever is in
the scene are sent, anything not listed counts as false, people who share a surname without a line are declared
unrelated, and a reply that invents a family tie gets **⚠ Not in the card** under it. The Aedo also never speaks in
your character's name: such lines are cut. Questions with `/` read the card and these ties before answering; a small
model still gets some wrong, so check what matters.

### Character pictures from a folder
Every card has its own folder in Calíope: `Pictures\<card name>\`, next to Play.bat (made the first time you open the card's *Characters* section). In the card editor > *Characters*:
- **🔍 Search my PC for the pictures folder…** picks your folder anywhere on the PC (or paste its address and press **Copy in**). Its pictures are copied into the card's Calíope folder, then shown for a check before **Apply**.
- **Open** shows the card's folder in Windows, to drop pictures straight in; **↻ Read it** reads what it holds now.
- Finished more pictures? Search again or drop them in: files with the same name are replaced.

Mood pictures may also be named by the mood (`standard`, `happy`, `sad`, `angry`, `disgusted`, `blushing`); one other picture in the folder (`Name 2.png`) is then the standard one.

The layout:
```
pictures\
  Quennell\1.png 2.png 3.png 4.png 5.png 6.png
  Nadia\1.png
  Bishop Corvin.png
```
- `1` Standard, `2` Happy, `3` Sad, `4` Angry, `5` Disgusted, `6` Blushing (or the card's own mood names).
- A single `Name.png` is used as the Standard picture.
- Folder names match characters without caring about capitals, accents or a missing surname.
- A preview shows what matched. Unmatched folders get a list: pick the character by hand, or **＋ Add as a new character** (the folder's name becomes a new character of the card, also added to games already using it). Nothing changes until **Apply**.
- Missing moods use the closest one (Disgusted → Angry, Blushing → Happy, otherwise Standard).
- The pictures are copied into Calíope and also update games already using the card. Run it again whenever you finish more pictures.

### Private cloud pictures (Cloudflare R2), optional
1. Settings > *Pictures in the cloud*: R2 account ID, bucket, access key and secret.
2. Card editor → **☁ Upload this card's pictures**.

The bucket stays private: Calíope signs every download with your keys and keeps a copy on this PC. The card only holds `r2:` links that nobody else can open.

---

## 5. The Muse

**🪶 The Muse** (left sidebar) is a writer's room with the same model that plays your games.
- Brainstorm worlds, characters, a new route for a card, a twist for your campaign. Talks are saved, and long talks are summarized as they go.
- **↶ Undo last** removes her last answer so you can ask differently.
- **✨ Make it a card** turns the talk into a card. The model is asked for one piece at a time (title, pitch, world, tone, each character's sheet, the opening), so the card always comes out valid. It takes one or two minutes on an RX 580.
- The preview offers **＋ Add to Calíope** (find it in New game; ✎ to edit) or **⤓ Save file** (a JSON card to import later).
- **👥 Add characters to a card** writes sheets (description, personality, speech, looks) for the characters of the talk and adds them to one of your cards. A character with the same name already in the card (for example one created from your pictures folder) keeps its pictures and anything written; only its empty boxes are filled. Games using the card get the characters too, not met yet.

**📚 Research a work** drafts a card from an existing anime, game or book series (needs the internet):
1. Type the work's name (or paste its wiki's address) and click **Find the wiki**. Fandom wikis are found by name; any other MediaWiki wiki works by address.
2. Tick the pages to read: the biggest character pages and lore pages (places, groups, powers) come first. Up to 40 pages.
3. **✨ Draft the card**: the world comes from the work's own page, each character gets its introduction, personality and appearance from the wiki, and each lore page becomes a lorebook entry. No model is needed, so it takes about a minute.
4. **See the card** (then ＋ Add to Calíope) or **👥 Add these characters to a card** you already have. With a talk open, the Muse gets a research note, so you can keep planning the story with her.

**🔗 Or read the pages you choose (any site)**, under the search box: paste links, one per line, from any site (Wikipedia, a fan site, a blog, a wiki with no API). Mark a line with `world:`, `character:` or `lore:`, or let Calíope decide: a page with Personality, Appearance or Abilities sections becomes a character, the first page the world, the rest lorebook entries. Menus, ads and footers are dropped; unreachable pages are skipped. Up to 30 pages, then the same **See the card** / **👥 Add these characters**.

The card comes without an opening: write one with ✨ Draft in the card editor, or ask the Muse; ✨ Fill adds speech styles. Wiki text is shared by its authors under CC BY-SA; the card is for your own games.

The Muse and your games share the model, so one waits for the other.

---

## 6. Pictures, music and voice

### Character pictures and moods
People tab or card editor → *🖼 Pictures and moods*: a main picture plus Standard, Happy, Sad, Angry, Disgusted, Blushing, and up to 12 moods of your own. Each comes from your PC (⬆) or a link (🔗).
- The character's picture appears **right before they speak**, and again when their mood changes.
- **The app chooses the picture**, by who the text shows talking (a name next to the line, *he* or *she* for the last one told about, or whoever was just described). The AI's own picture marks only count where the text does not tell, and are not sent back to it. In a one-to-one character chat the AI still picks the mood.
- The mood comes from the narration: *she smiles* shows Happy, *he glares* shows Angry, *she blushes* shows Blushing.
- When your character's sheet says whether they are a woman or a man (a *Gender* field, or the description), each turn reminds the AI how others should speak of them.
- Pictures added to a character in the **card editor** also reach the games already started with that card (unless you changed that character's pictures inside the game).
- **Click any picture in the story** to see it big (Esc closes).
- **Your own picture**: click the circle beside your name on the Sheet.

### Scene pictures and the map bag (optional, needs internet)
Settings > *Scene pictures*. When a scene starts (a new place, a fight), the Aedo first describes the place in detail (architecture, windows, light, air, weather, the people there) and a picture of it is painted above the reply. **🖼** under any reply paints *that moment* instead: the place plus each character in view with their saved looks (hair, eyes, build, clothes) and what they are doing. Names never leave your PC; people are described by their looks. Places the card has a fixed picture for use that picture instead (no painting, no internet).
- **Pollinations** (free, no account) is the default. **PixAI** can be used with your own API key and model ID.
- Only the description of the place leaves your PC: names are removed and your messages are never sent.
- **🎒 Map bag** (Map tab): the first picture of each place is kept on its own, and **📌** keeps any other. Each shows the place, in-game date and Canto.

### 🌐 Playing in Portuguese and translating cards
- **Language of this story** (start screen, under the starts): *As in Settings*, *English* or *Português (Brasil)*, for this game only. Choosing Portuguese for an English card also translates the card's opening when the story starts (about half a minute); the Aedo then writes the whole story in Portuguese. Restart and ⟳ Update from the card keep the game's language.
- **🌐 Translate a card** (New game > 🌐 on a card): a Portuguese copy of the whole card, made by the story model in the background while you keep playing: descriptions, lore (its trigger words get Portuguese ones too), characters' texts, openings, starts, scenes and adventure parts. Names, pictures, the card's sheet and its INFO block stay as they are. Progress shows on the card (**Stop** cancels); the copy appears as *"<card> (Português)"*. A big adventure like Phandelver can take an hour. The original card is never changed.

### ✴ Arsenal: named techniques and spells
On role-play cards Calíope keeps every character's named techniques, shounen style. To keep room for the story, the
technique rules reach the AI only when a fight is on or your last two messages attack, use magic, name a [technique]
or awaken; so does any numbered or listed card reminder whose label is about fights or EXP ("3. EXP & OVERRIDE:").
- **Yours:** write the technique's name in [brackets] in your message, e.g. `*I raise my katana to my chin.* [Chou no Mai - Manabiki] *I vanish into a single piercing thrust.*` The app keeps it with what your message showed (✴ under the message). Commands like `[Override: …]` and dice are not techniques.
- **The characters':** when Nadia uses a move in a spar, the Aedo names it and the reply shows it as a call-out (**『Crimson Fang』**). Nadia keeps it: the next time she fights, it comes back with the same name and look. The Aedo may invent new moves on the spot; each one is remembered.
- **Power follows the user:** each technique keeps the tier it was first used at (Beginner, Expert (Mid), 4-Circle…), and its strength and flavour follow its user's current power (Circle for mages, aura tier for swordsmen, both for Dual-Pathers). The same move grows with its owner.
- **✴ Arsenal tab:** everyone's techniques, how many times each was used; ✎ edit the name, power or description, ✕ forget, ＋ add one by hand. Undo takes back the techniques of that turn.

### Jukebox
**🎵 Music** → add songs from your PC (or direct audio links) and tag them with moods (tavern, forest, dungeon, combat, boss, victory…).
With **Auto**, the music follows the scene: combat music during the fights the Aedo marks.
**🔁** loops the song that is playing (it stays even when the scene's mood changes) until you click it again.
- **Moods:** calm, tavern, exploration, town, forest, dungeon, mystery, tension, combat, boss, victory, sad, romantic, horror, epic, and (v2.48) **academy**, **festival**, **night** and **training**. Scenes are read in English or Portuguese.
- **Tagging by name:** a song added with no mood picked gets the moods its name suggests ("Final Boss Battle" → boss, combat; "Taverna do Porto" → tavern). Each song shows *Its name suggests: ＋ night*; **✨ Tag by name** tags every untagged song at once.
- **Finding and tagging many:** search by name, the *Untagged* filter, the mood cloud (click a mood to filter; empty moods are faded). Tick songs to tag them together: click a mood to add it to all, right-click to take it away.
- **Auto off:** a *Mood…* box next to the player plays the mood you choose.

### Narration voice
Settings > *Narration voice*:
1. Download the voice program (Piper, about 25 MB) and a voice (about 60 MB each): Lessac, Amy, Ryan (English US), Alan (English UK) or **Faber** (Português do Brasil).
2. Pick it as *Voice for 🔊*.
3. **🔊** on any reply reads it aloud (⏹ stops), or turn on *Read every new reply aloud*.

It runs on the processor, so the story model keeps the graphics card. Each reply is read once and kept.

### Themes
Black, violet and orange. The dark theme (☾) leads with violet and the light theme with orange.

---

## 7. How the Aedo remembers

**The recent story comes first.** When a turn's extras would push the last messages out of the model's window, they give way one by one: new-character looks, all but the first lore entry, older memories, character notes, rulebook passages, then the rest of the memories and lore. With the scene director on, lore about someone who is not there (and whom you did not name) is not sent.

The model can only read a limited amount of text at once (the **context window**, usually 8192 tokens), so Calíope layers memory:

| Layer | What it holds |
|---|---|
| Recent rounds | The last ~10 exchanges, word for word (adjustable) |
| **Cantos** | A chronicle of every closed chapter |
| Summary | Older events, one line per round, written by the app from what was said (no AI call, nothing invented) |
| Memories | Important facts, found again by keywords or by meaning when they matter |
| Pinned memory box | Up to 2,000 characters you write; always included |
| Game state | Sheet, bag, quests, relationships, clock, resources: kept by the app |
| Lorebooks | The card's and yours, added when their keywords come up |

**Code keeps what it can; the AI narrates.** After each reply code moves the clock (talk a few minutes, a meal 45, a walk 30), writes appointments from plans that name a day ("meet me on Friday"), moves you between the card's places when you say you go there ("I walk to the Library"; if you leave without naming one of them, the AI says where you ended up) and picks the music mood (a fight is always combat). On cards that keep a bag, the AI only writes a short tag when you really receive or lose something (money, items) and the app applies it; undo takes it back. A new name in a reply gets a **➕ Add Mira?** button: the profile is written only if you click.

A short second call (the **tracker**) asks only about what the exchange raises (wounds, quests, travel, relationships, promises, study...). With nothing raised it is skipped, and those replies are read together a few turns later.

A warning shows under a reply that names the wrong week day or the wrong amount of money or Mana, where a character you hid or took out of the scene speaks, or where you are told you cast a power that is not on your sheet. Nothing is cut.

---

### Stats and levels
**Card editor → Stats and levels** holds what exists in a card's world: **number** stats (min, max, start, unit) and
**ladders** of steps (D- … SSS+, Beginner … Master), each with an icon, colour, description, small / medium / big change,
levels (a prompt and what they unlock), the value assumed for a character who only has a tier, and the starts that use
it. **Zero rules** describe rare exceptions ("if Martial is 0, Magic becomes 20 and these stats are locked").
Importing a card reads what its text spells out clearly. **🔍 Read from the card** does the same for a card you already
have, and **✨ Fill the gaps with AI** writes only empty boxes. Nothing is kept until you save the card. Up to 30 stats.

**Stats that change in play.** Tick **Changes in play by these steps** on a stat (off by default). When an exchange names it
about you, the second AI call says only which stat, up or down, and small, medium or big; the app adds that step: to a
number inside its limits, or as EXP on a ladder's `Grade [EXP/100]` bar (a loss never drops a grade). Once per stat and
direction per story day. Stats paid by Fight EXP rules and stats locked by a zero rule are left alone.

**What a level unlocks.** When your message is about a stat (its name, or magic for a magic stat), the AI is told what
your current level of it allows (up to three). When a turn takes a stat to a higher level, the line under the reply
says what it unlocked.

**Out of reach.** With the Challenging or Dice style, outside a fight, trying something of a tier above yours (*"I cast a
3rd circle spell"* as a 1-Circle) fails: the app decides it before the reply, tells the AI to narrate the failure and
says so under the reply. A numbered step counts by itself; a named one (*Expert*) only with the stat named.
[Override: …] is never refused, and the Free style changes nothing.

**The sheet is picked from these lists**, on the start screen and in the Sheet tab. A sheet field with a stat's name
becomes a list, and ladders without a field of their own go into the field named like their group (`Tier` for group
`tier`). Other fields are typed. A new game fills a blank attribute or grade with the stat's starting value; tiers
start empty. Zero rules hold in play: the locked side keeps its value and earns no EXP. Changing the zero in the Sheet
tab lifts the lock, but the values the rule had set stay until you change them. Cards without stats are filled by
typing, as before.

**Combat (cards with stats).** A game fights in one of three styles: **Free** (the default: the AI narrates as always),
**Challenging** or **Dice**. In Challenging, attacking a character by name starts a fight and, before each reply, the
app compares the two on strength, speed and durability, decides whether your hit lands (an opening has to be built
against a better opponent; a [technique] or a trick builds it faster), counts the strain of going all out and a fewest
number of exchanges, and tells the Aedo the result. **Dice** is the same, except that each attack is rolled instead of
building an opening: it lands 65% of the time against an equal, 40% against a better opponent, 15% against one far
above (only with a technique or a trick) and never against one beyond reach; a technique or trick adds 10, going all
out adds 10, and [Override: …] lands without a roll. The AI is told only "blocked" or "lands", never the numbers.
Writing the reply again keeps the roll; undo and rewind take it back, and sending your message again (even edited)
rolls anew. The **Fight** box at the top of the Sheet tab switches the style, shows the opponent, the three levels, the
difficulty, the exchange, the opening dots (in Dice, the roll), the strain dots and the last result, and lets you
change or correct the opponent or end the fight (no EXP). Nothing is added to the story text. The card editor's
**Combat** area (under Stats and levels) sets the starting style, what each side is measured by, the words the app
listens for, the name of the tiredness, optional sentences and the rule sets the app applies itself; empty parts use
the app's guess.

### Compiled card (a shorter description)
In the card editor, **Compiled card → 🗜 Compile card** cuts a long description into blocks, copied word for word (no
AI writes any of it, so nothing is invented). Ticked blocks (up to about 1,200 tokens) are meant to be always in the
prompt; the others get keywords and become lore. Adjust ticks and keywords, or paste your own short description, then
**Save** the card. A check lists any sentence of the original that would be lost and any block no keyword can reach.
The original description is never changed. While **Use the compiled version in the game** is on (it is by default),
the game reads the short version, and the other blocks come in as lore when a keyword is said (the card's own lore
entries go first; the lore budget fits only a few blocks per turn). A game already running needs **⟳ Update from card**.
The original is used when the switch is off, when the description changed after compiling, or when nothing is ticked.

## 8. Rulebooks and skills

**📚 Rules** (on the home screen): rule sets and rulebooks, saved once and ticked on each card (card editor → *Rule sets & rulebooks*).
- **＋ New rule set:** your own short rules (the Combat Spectrums, a magic system, house rules), with when they reach the Aedo: **Always**, **In fights and shows of power** (a fight is on, or the turn talks of attacking, duels, strikes, speed, power… in English or Portuguese; add your own words), or **When these words appear** (your trigger words). Rules that don't apply this turn stay out, so they never crowd a quiet scene.
- A rulebook's own *Core rules* (the old house rules) can be set the same way.
- **⚔ Count fights and give EXP** (v2.50, role-play cards): the Aedo only marks where a spar, duel, battle, drill or lethal trial starts and ends; Calíope counts the exchanges (each of your turns with an attack, a parry, a spell…) and pays the EXP into the sheet's *Grade [EXP/100]* bars. A short spar gets the low end of its range, a long one the top, and a spar that runs long counts as a battle. Then the Attribute bonus, the day's streak (1st, 2nd, 3rd+ fight) and the result (a loss keeps part of it) apply; the first stat named gets it all, a second one half. A full bar raises the grade. The lines show under the reply (*⚔ Spar with Nadia: won, 3 exchanges · Body +17 EXP → D+ [37/100]*), and undo takes them back. **Academy numbers** fill the form in one click. A fight the Aedo forgets to close fades out after 4 quiet turns, with no EXP. **EXP outside fights** (empty = off): type an amount for study, training or a breakthrough, and the tracker only names which one happened and on which stat; Calíope adds your number (no bonus or streak, once each per stat per story day, or once per tracker run on a card without a calendar). While any amount is set, totals the model writes for filled bars are ignored, and no event EXP is added for exchanges with a fight. It can show up a reply or two late, because quiet turns are read later.

**Rulebooks:** import a PDF or text rulebook, then tick it in a card's *Rulebooks*.
- When a turn touches a rule (grappling, falling, frenzy…), the Aedo gets the matching section, and **📖 Rules used** shows which.
- **House rules** win over the book.
- Scanned books need the free [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki).

**🧩 Skills** are folders with a `SKILL.md` (style guides, genre advice). Install them in the Skills window (it asks before replacing one you already have) and attach up to 3 to a card. Skill scripts are never run.

---

## 9. Your data, backups and privacy

Everything lives in `backend\data` (with Play.bat) or `Caliope\data` (with the exe):

| Item | Where |
|---|---|
| Games, cards, characters, memories, settings | `rpg.db` |
| Daily backups | `backups\rpg-<date>.db` |
| Pictures (uploads, downloads, card folders) | `portraits\`, `cardpics\` |
| Music | `music\` |
| Voice program, voices and spoken replies | `voice\` |

**Backups:** once a day everything in `rpg.db` is copied to `backups`, and the last 7 days are kept (Settings > Backups: *Back up now*, *Open folder*, how many days). The picture and music folders are not in these copies: copy the whole `data` folder to keep them too. Your saves include the keys you typed in Settings, so do not share that folder.
To restore:
1. Close Calíope.
2. Rename `rpg.db` (keep it).
3. Copy a backup into `data` and rename it `rpg.db`.
4. Start Calíope again.

**What goes online, and only if you turn it on:**
- scene picture descriptions (Pollinations or PixAI)
- R2 uploads and downloads
- downloads of the engine, models and voices from their official sites
- an online model, if you set one

Everything else stays on this PC. Calíope only answers on this PC (127.0.0.1) and refuses requests from other websites.

---

## 10. The Windows program (Caliope.exe)

Run **`build-exe.bat`** (after Play.bat ran once). It builds the folder `Caliope\` with **Caliope.exe**, which needs no Python or Node.js.
- Its saves are in `Caliope\data`, the engine in `Caliope\engine`, skills in `Caliope\skills`. Rebuilding replaces only the program files, never these folders.
- The first build copies your saves from `backend\data` (and from the old `LocalRPG` folder of v1.x; delete that folder afterwards).
- Copy the whole `Caliope` folder to move it. An installer is planned.

---

## 11. Settings worth knowing

| Setting | What it does |
|---|---|
| AI engine | Built-in (Calíope's own engine) or another server (an online service with your API key) |
| Fast game opening | Saves what the engine read of a game to disk; opening it takes seconds |
| Context window | How much text the model reads at once; must match the model (8192) |
| Reply length | Short, medium or long replies |
| Repeated phrase penalty (DRY) | Built-in engine only; off by default |
| Rounds kept word for word | How many recent exchanges stay complete |
| Track the sheet automatically | The tracker after each reply (turn off for speed) |
| Skip tracking on quiet turns | Faster talk scenes |
| Track by code (lighter) | The app reads attitudes and promises, keeps the memories, pays study and training of a stat you name (“I train my Body”), applies damage and costs the story gives in numbers (“you take 5 damage”), and notes nightfall or rain on cards without a calendar. The second AI call only for the rest (quests, wounds without a number, sheet values), when the words are about you and the game can use the answer. Off: the AI does them, slower |
| Summarize old messages | The rolling summary |
| Scene director | The app keeps [who is in the scene](#who-is-in-the-scene) and tells the model only about them |
| Scene pictures / Painted by | Pictures for new scenes; Pollinations or PixAI |
| Narration voice | Piper voice, speed, read every reply |
| Backups | Daily copy, days to keep |
| Open in its own window | App window or a normal browser tab |
| Interface language | English or Português (Brasil) for menus, buttons and help, and for the app's own lines in the chat: ✨ uses, dice, rests and the update lines under replies. Changes at once. The story's language is set apart (*Language of the story*); in a Portuguese story the tracker also writes its reasons and notes in Portuguese. Your own messages and the Aedo's story are never changed |

Without any setting, the app also stops a reply to a short message once somebody asks you something, cuts sentences that decide or think for your character, asks again when a reply comes back empty, cuts paragraphs copied from its last eight replies (asking again when little is new), asks for a new scene after time passes, cuts sheet lines the model makes up inside the story, and marks who is in the scene as he or she when the card makes it clear.

Every setting has a **?** with a short explanation.

---

## 12. Troubleshooting

| Problem | Try |
|---|---|
| "Cannot reach the model server" | 🧠 Models → **Load** a model (wait until it says Ready). |
| Engine: out of memory | Lower *Context window* to 6144 or set *GPU layers* to ~28. Close other programs that use the graphics card (games, LM Studio). |
| A game opens slowly after an update | The first opening reads the card again; later ones load it from disk. |
| Replies are slow | *Reply length*: short. Turn on *Skip tracking on quiet turns*. Fewer *rounds kept*. |
| The game opens in an Edge window, not the app window | The app-window package could not be installed. Delete `backend\.venv\window-tried` and run Play.bat again (needs internet). Edge works the same. |
| The interface looks old after an update | Close the game window and run Play.bat again (it rebuilds the interface). |
| A picture doesn't show | Links can break; use 📂 pictures from a folder or ⬆ from your PC. |
| Something else | Open `backend\data\caliope.log` (the app's messages and errors) and copy its last lines when asking for help. If the app does not start at all, the black window shows the reason. |

---

## 13. For developers

Calíope is a FastAPI + SQLite backend (`backend/app`) that serves a React + Vite interface (`frontend`).
`AGENTS.md` explains the layout and the rules that keep the app working.

- **Development mode**: `start-backend.bat` and `start-frontend.bat`, then http://localhost:5173.
- **Tests**: no GPU, network or model needed (a fake model is used).
  ```
  cd backend
  python -m unittest discover -s tests -t .
  ```
  and, for the interface, `cd frontend; node check-names.mjs; npm run build`.
- **Measuring the real model** (close Calíope first; your saves are only read, a copy is used):
  `backend\.venv\Scripts\python.exe tools\measure.py turns --card "Card name"` (or `canon`, `bench`).
- **CI and releases**: GitHub Actions runs the tests on Windows for every push. Pushing a tag `v*` builds
  `Caliope.exe` and attaches it to a **draft** release for you to check and publish.
- **API**: http://127.0.0.1:8000/docs. Turns stream as server-sent events (`user_message`, `progress`, `token`,
  `assistant_message`, `state`, `done`, `error`…).
