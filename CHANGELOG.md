# Calíope: version history

Newest first.

| Version | What came |
|---|---|
| **3.32.0** | A character can be kept out of every scene until the player's sheet says so (`only_if`). A start of a card can begin at its own hour (**Hour the story begins** in the card editor); after time passes the AI is told to open a new scene; invented sheet lines are cut from replies; a character can be kept out of every scene before a story day (`from_day`); a field the app decides can list other words for its values (`also`); copied paragraphs are looked for in the last eight replies |
| **3.31.0** | A card's field can be changed by the app on a given story day, once the reply tells it, or when that day ends (`turns` in `field_rules`), or when your own message does it; a reply to a short message stops once someone asks you something; sentences deciding or thinking for you are cut; an empty reply is asked for again; paragraphs copied from the last replies are cut, and a mostly copied reply is asked for again; people in the scene carry their pronoun; older rounds are folded away less often; an optional repeated-phrase penalty (DRY) for the built-in engine; Personal cards and internal notes are no longer in the repository; examples and tests use invented names; the Fight EXP preset is now **Academy numbers**; `[if rel Name: >=50]` in card text opens a part only at that relationship; lore named in your newest message gets the room first; redoing `/places` stays with the app; endings take up to 12 conditions; the Muse shows its errors; **Stop** works while the model loads; a technique mark with no owner no longer loses the reply; Restart keeps your skills, sheet choices and memory box; a save point no longer breaks Undo in another game; the Fight panel reads the card's attributes; `/esperar` passes the time; endings are checked with everyone hostile; up to six portraits a reply; the app picks each character picture by who the text shows talking, and picture marks are no longer sent back to the AI; a value your message brings about is chosen before the reply, which is told it (`note`); the AI is reminded how others speak of your character when your sheet says woman or man; **GM notes** written as tags are cut from replies |
| **3.30.0** | `/places` and a list in the World tab with **Go** buttons; places can be hidden from the player until the story names them |
| **3.29.1** | Cards with places: when you leave without naming a listed place, the AI says where you are again, so the location no longer stays on the old one |
| **3.29.0** | Card editor: characters open and close (with expand all / collapse all) and are split into parts; each has its own attributes from the card's stats, which the AI can fill; not sent in the story |
| **3.28.0** | Line-by-line audit: a card's out-of-story commands answer in full; sending or regenerating a command the app answers no longer goes to the AI; Restart keeps your character's sheet; translated cards keep their commands and endings; Find systems reads the whole card; the part of a reply where the narrator starts speaking for you is cut |
| **3.27.0** | The card editor edits commands, endings, cover, Play Guide, suggestions and start values; characters in the scene keep their hair, eyes and clothes; `[if date: …]` for a weekly timetable; the .caliope file takes the cover and ending pictures; saving a card no longer forgets its picture folder |
| **3.26.0** | Code counts, the AI interprets: lore and instructions follow the sheet, commands the app answers without the AI, fields that change once with floors, cards without dice; the launcher test no longer leaves a false error on the loading screen |
| **3.25.0** | A card file may add `/` commands, several endings, a Play Guide, suggested replies and sheet values per start, and a cover; mood pictures named by mood are read; stats are asked about only when your message touches them |
| **3.24.1** | The app's private notes are cut from a reply that copies them |
| **3.24.0** | The whole character is made before the story starts (every card); the whole Appearance is read; a card's scenes follow the Specialty |
| **3.23.0** | New game: Specialty choice (Smuggler on the night route), tiers and title left blank are "none", no combat log or year to fill |
| **3.22.2** | To-do list: the chapter title stays by code until you decide |
| **3.22.1** | To-do list: what the saved card is still missing |
| **3.22.0** | Challenging and Dice combat tried on the real model (docs/MEDICOES.md); `tools/measure.py fight` repeats it |
| **3.21.2** | To-do list: note on the In the scene line |
| **3.21.1** | To-do list: what a real-model run showed of the lines under replies |
| **3.21.0** | A smaller fixed prompt: the technique rules and the card's fight reminders go only when a fight or a power is in play; on the measured card the story kept up to 11 messages (was 7) |
| **3.20.0** | Measured whether the model writes tags for quests, places, wounds and spending: 4 right of 16 and 8 out of place, so they stay with the AI; `tools/measure.py tags` repeats it |
| **3.19.0** | Measured the second call on the real model (docs/MEDICOES.md); `tools/measure.py second` repeats it |
| **3.18.0** | Outside fights (Challenging and Dice styles), trying a tier above your own fails: the app decides it before the reply and says so |
| **3.17.0** | What a level unlocks is used: told to the AI when your message is about that stat, and shown under the reply when you reach it |
| **3.16.0** | A stat ticked *Changes in play* now moves by the card's small, medium or big step: the second call only names the stat, direction and size, and the app adds it |
| **3.15.2** | Docs: the top of docs/M6-DESIGN.md says piece 3 is built |
| **3.15.1** | Docs: the M7 design is back in docs/M7-DESIGN.md, marked as built; the owner's to-do list is in docs/A-FAZER.md |
| **3.15.0** | Audit 3.14 (docs/AUDITORIA-3.14.md). Fixed: re-sending a message pays a named skill again; undo no longer leaves a removed reply in the story summary; settings keep sane numbers; a repeated character name is explained; fewer wrong “speaks” warnings; two small web and skill-link guards. With *Track by code*: study and training of a named stat, damage and costs given in numbers, nightfall and rain are read by code; a complete sheet in lines and chapter titles need no AI call |
| **3.14.0** | A chapter's chronicle and the recap are written by code from what was said, like the summary (the model continued the story instead, and an invented chapter stayed in the prompt for good). The AI only names the chapter; the epilogue is still written by the AI |
| **3.13.0** | The story summary is written by code: one line per round (what you said or did, how the answer began, who was in it), no model call. The model used to continue the story instead of summarizing it, and what it invented came back as if it had happened. Saved games replace their old summary the next time it is updated |
| **3.12.0** | A shorter story summary: asked for about 150 words (was 230) and capped at 300 tokens (was 500, which it reached), ending at a whole sentence. Less detail about old events, a faster wait after the reply |
| **3.11.0** | With *Track by code*, the second AI call runs only when its answer can change something: nothing the app would throw away, and wounds, study and sheet values only when the words are about you ("students study" no longer counts). The status block the model gets no longer repeats the time and relationships, nor unknown values (about 150 to 70 tokens on one saved game) |
| **3.10.0** | Lighter turns: the story is read ahead once per reply (it was twice); when the window is tight the summary folds two rounds at a time instead of one every reply; with *Track by code* (new, on) the app reads attitudes and promises and keeps each exchange as a memory, and the second AI call runs only for the rest. It reads free text less well than the AI |
| **3.9.0** | Smaller prompt (M9): with the scene director on, lore about a character is sent only while they are there or you name them, and no looks are invented for a newcomer while someone is there; when the recent story would not fit, this turn's extras give way first (extra lore, older memories, notes, rulebook passages). Measured on one saved game: history 6, 4, 3, 3 messages (was 4, 1, 1, 1) and 75 to 88 s of prompt reading per turn (was 105 to 108) |
| **3.8.0** | Reply guard (M8): a warning under the reply when someone you took out of the scene speaks, or when the story says you cast a power that is not on your sheet (besides wrong day, wrong amounts, hidden characters and family ties). Nothing is cut |
| **3.7.0** | Scene director (M7 stage 2): each character can have a goal and a schedule (days and parts of the day → place, from day N) in the card editor; the schedule brings them in when you arrive, time skips or the part of the day changes, one a turn; the model is told their goal and when you do not know each other |
| **3.6.0** | Scene director (M7 stage 1): the app keeps who is in the scene, from the story and your corrections (the "In the scene" line); the model is told only about them and their attitude; your movement counts before the reply is written; switch in Settings. Card schedules and goals are stage 2, not built yet |
| **3.5.0** | Combat (M6 piece 3, part 3): the Dice style. Same gap, fewest exchanges and strain as Challenging, but each attack is rolled (65/40/15/0%, +10 for a technique or trick, +10 all out; Override needs no roll); the Fight box shows the roll |
| **3.4.0** | Combat (M6 piece 3, parts 1 and 2): in the Challenging style the app compares the two fighters, makes a hit build an opening, counts strain and the fewest exchanges, and tells the Aedo the verdict. Free (today's behaviour) stays the default. A Fight box in the Sheet tab (style switch, opponent and their values, levels, opening and strain, end the fight) and a Combat area in the card editor; the style switch and your corrections survive regenerate and undo. The Dice style is not built yet |
| **3.3.0** | The sheet is picked from the card's stats (start screen and Sheet tab); zero rules set and lock stats, and locked stats earn no EXP |
| **3.2.0** | Personas also keep the card's sheet and your skills. Cards hold their stats and levels (editor, read from the text on import, AI fills only empty boxes); stored only, not yet used in play |
| **3.1.0** | EXP outside fights is added by code: set amounts for study, training and breakthrough in a rule set and the tracker only names the event; "unknown" is no longer saved over a card's field. Code over model: the app keeps time, appointments, the card's places, the music mood, money and items (by tags) instead of asking the tracker; the tracker asks only what a turn raises; new people are offered with a button; warnings for a wrong day, wrong amounts and hidden characters speaking |
| **3.0.1** | Audit fixes, stage 0: Caliope.exe starts again; ↻ Update from the card keeps the skills you wrote; commas, spaces and decimals can be typed in the card editor and Settings; the card editor asks before throwing away unsaved work or generating over a card. Stage 1: Continue and Stop clean the reply like a normal one and can be undone; old rounds are summarized before they drop out of a big card's prompt; only /fix and /correction save story facts; /roll and /wait need the exact word; day numbers follow the calendar; fewer wrong Buy buttons and wrong people in scene pictures. Stage 2: save points keep Cantos and kept pictures; translation leaves scene-branch marks alone; one portrait viewer; only a leftover engine is closed at start; saved keys are shown as dots; skill downloads are checked at every redirect and replacing a skill asks first; Forget asks; the calendar boxes keep what you type. Stage 3, part 1: leftover tabletop wording removed from screens and prompts (no armour class or ability modifiers); new rulebooks start as "Other". Stage 3, part 2: unused code, endpoints, styles and translations removed; the powers editor no longer shows per round, Range or Hit +. Stage 3, part 3: 517 unrelated skills, the D&D example card and old planning documents are no longer shipped |
| **3.0.0** | **Roleplay first.** Tabletop (D&D) mode removed. Faster turns (the notes are read ahead, ~140 tokens read per turn instead of ~1,500), games open from disk, 8-bit engine memory, a short capped tracker. Fixed scenes chosen by your sheet, one step at a time. Family-ties table with a warning for invented ones; no lines in your name; questions to the Aedo read the card. Six game tabs, folding card editor, reading progress and prompt list. |
| 2.51 (never tagged) | Prompt budget with a floor for the recent story; card compiler and canon check |
| 2.50.2 | Audit fixes: fight EXP the Aedo also wrote in its block is no longer paid twice; Continue hides and keeps fight and technique marks; switching Origin back on the start screen resets the gold; a resent message during a fight still counts its exchange |
| 2.50.1 | Mission board: grade names up to 24 letters ("Outskirts", "Expedition" were cut to 8) |
| 2.50.0 | Compendium part 2: ⚔ Fight EXP in rule sets: narrated fights counted by the app (exchanges, kind, result), EXP paid into the sheet's bars with bonus, daily streak and grade-ups; academy numbers in one click |
| 2.49.0 | Prettier menus and loading window: a starry home with glowing icons and an ornament line, hub doors that rise in, glow and lift on hover, a glowing Continue button; the loading window is now a card with a violet glow, ornamented corners, a violet-to-orange bar with its percentage and little tips |
| 2.48.0 | Jukebox: songs tagged by their names (✨ Tag by name, suggestions), four new moods (academy, festival, night, training), Portuguese scenes read for the mood, search, Untagged filter, tag many songs at once, choose the mood by hand with Auto off |
| 2.47.0 | 📚 Compendium: rule sets written in Calíope, ticked per card, sent always, only in fights and shows of power, or on trigger words |
| 2.46.0 | 🔗 The Muse drafts a card from any web pages you give (not only fan wikis): world, characters and lore |
| 2.45.0 | 🌐 The story language per game (an English card played in Portuguese, its opening translated) and Portuguese copies of whole cards and adventures; a card's number can start from a choice (gold by origin, say) |
| 2.44.0 | ✴ Arsenal: named techniques and spells of the player and the characters are kept (your [brackets], the Aedo's call-outs), reused with the same name and look, their power following the user's tier; an Arsenal tab to edit them |
| 2.43.1 | Pictures follow the feeling: shown before a character's first line and again only when their mood changes (back to Standard too), never repeated in the same mood; up to six characters per reply instead of two |
| 2.43.0 | The card's default start can have its own name, framing and fixed scenes, like the other starts; characters keep longer texts (description 1500 characters, looks 200 per field) |
| 2.42.0 | ⟳ Update from the card: a running game takes the card's new characters, lore, rules, calendar and sheet, keeping its story, relationships and changes |
| 2.41.2 | 12 more race emblems: gnoll, grimlock, hadozee, harengon, hexblood, hobgoblin, kalashtar, kenku, khenra, khoravar, reborn, firbolg |
| 2.41.1 | New PixelLab emblems: 16 more races (aarakocra, aetherborn, aven, bugbear, bullywug, centaur, changeling, duergar, genasi, flamekin, giff, gith, githyanki, githzerai, grung, kithkin, half-elf) and 9 background types (acolyte, criminal, noble, sage, soldier, sailor, outlander, artisan, hermit) shown in the character builder |
| 2.41.0 | Characters of one route: a card character can be set to appear only in one start (the night school's students stay out of the academy route); a Rainy climate (four seasons, rain and fog much more often) |
| 2.40.3 | `/correction <fact>` (or `/correção`): the Aedo's last story reply is written again with your fix, the story goes on from there, and the fix is kept as a story fact; a half-elf emblem, and related races borrow a kin's emblem |
| 2.40.2 | Risky blasts: a spell area that would catch you or an ally asks "Cast it anyway?" instead of refusing; Sculpt Spells (Evocation) spares you and your allies |
| 2.40.1 | Code audit: a refused spell or option no longer spends your action or slot; opportunity attacks need reach; the chat reader ignores questions, "if…" sentences and "I don't use…"; spell names aren't translated; spell-count formulas from homebrew files are read safely; odd class tables and calendars no longer break a sheet or card; 160 server messages now in Portuguese; dead code removed; a test that starts the web server and calls its endpoints |
| 2.40.0 | 5e level-up: new cantrips and spells chosen at level-up (spells known, spellbook, Mystic Arcanum), checked against your class list and slots; "What changes at level N" (proficiency, HP, slots, the class table's columns, uses, spells); 📜 Levels table of all 20 levels; spells known / prepared counted on the sheet, spellbook spells ticked as prepared; feature texts read Cover and filter links correctly |
| 2.39.0 | 5e resources and fights: a Resources section (uses, pools with amounts, spell slots by level, pact slots, spell DC and attack); features and spells named in the chat are spent on the sheet (English or Portuguese); spells in fights spend the slot you choose and roll (attacks, saves with half damage, areas, healing); Divine Smite after a melee hit; Rage and Sneak Attack change the numbers; Shield and Uncanny Dodge taken for you on enemy turns |
| 2.38.0 | 5e creation: the class's and background's starting packages (pick a or b, choose the weapon or focus), or the class's starting gold (roll or average) and a shop at the Library's prices (return what you bought); spells only from your class's list (SRD lists built in, or your 5e.tools sources.json), and classes without magic get none |
| 2.37.0 | Battle map tools: 📏 measure (5 ft per square, 5e or 5-10-5 diagonals, walking cost and movement left), 🔥 areas of effect (spheres, cones, lines, cubes; your spells fill in their own shape; everyone inside listed, allies flagged), 🗺 the map big in the middle of the screen |
| 2.36.0 | Card sheets grow: a shop (parts you own; buy with the card's money by price tier; wager and mission parts are won, not bought), a bounty board (jobs drafted by the Aedo each week, pay and level by grade, accept / done / failed, mission log), a ranking ladder (duel results move you up; protection days; last 3 duels) and a step ladder (romance, one step a day); the tracker reports purchases, parts won and ladder steps; Black Sheep set up |
| 2.35.1 | Characters who speak get their picture even when the model forgets the tag (mood read from the text, two per reply); /fix keeps a corrected story fact for good (and the Aedo saves the facts you correct); 📌 facts listed in the Sheet tab |
| 2.35.0 | Sheets from any card: a card's own stats, XP → level and a loadout from its catalogue, on the start screen and the Sheet tab, checked and computed by the app (budget, level locks, net modifiers, speed, derived maximums); the tracker reports changes; 🧩 Card sheet in the card editor with 🔍 Find systems (reads the card's lorebook); Black Sheep set up |
| 2.34.1 | Your picture on the start screen: clear 📁 From this PC and 🔗 Link buttons, or click the picture |
| 2.34.0 | Portuguese all the way: round cards, flavour lines, ✨ uses, dice, rests and update lines translated on screen; the tracker's reasons and notes in the story's language; the last untranslated screen lines |
| 2.33.1 | Your skills on the start screen and in the Sheet tab, always in front of the Aedo, used by naming them in the story (cost paid by the app); your character's picture on the start screen and big on the Sheet tab |
| 2.33.0 | Companions with faces: "Set up your companions" on the start screen (name, background, appearance, personality, pictures with named moods; kept on the card or for one game); their Standard picture on their first turn in a fight; mood pictures in the story |
| 2.32.0 | Cards with their own sheet are filled on the start screen like a D&D sheet; Stats with EXP bars that raise the grade when full; the card's rule text (">=8") is never taken as a value; no tracker strip over role-play stories |
| 2.31.0 | The new home: four illustrated doors (Games, Library, Calíope settings, The Muse); the Library by system (D&D 5e: compendium folders, bestiary, rulebooks); quick links on the left bar (Home, Continue, Games, Saves, Library, Muse, Models); ornaments in both themes |
| 2.30.0 | 📦 Export on every card tile and in the card editor; "Want to describe it?" after each part of your turn; the round card told by turns with your words and companion flavour; portrait tokens on the battle map; companion pictures on their sheets; 18 more race emblems (Goliath, Halfling, Minotaur, Kobold, Lizardfolk, Satyr, Vampire…) |
| 2.29.1 | A book's placeholder classes are left out of the builder; hide repeated entries and choose each book's rules list (2014, 2024 or both) in the Library |
| 2.29.0 | Your turn by the 5e rules (action, bonus action, movement, reaction, End turn) with the option list sorted by cost; companions with 5e sheets built by the system around your hero or step by step; class and race emblems; ▸ details on classes, races and backgrounds; equipment categories; one Sheet tab (Status merged into it); the sheet owns gear and notes; fight damage reaches the sheet; the Aedo no longer acts for you when the app starts a fight; personas bring their world additions |
| 2.28.0 | The D&D 5e sheet kept by the app: drag and drop from the Library with rules checks, the builder, level-ups, features with Use buttons, convert an old sheet; fights and checks read it |
| 2.27.0 | The new look (rail, top bar chips, party / tracker strip, bigger tabs, both themes); the D&D 5e Library (SRD built in + your own 5e.tools files); adventure cards tied to a system |
| 2.26.0 | Companions (up to 3 per card, the Aedo voices them, Calíope plays them in fights, healers heal), Play solo with fights scaled to one hero, 5e death saving throws |
| 2.25.3 | Click a story picture to see it big; card pictures reach running games; the face follows the text when the Aedo forgets the mood |
| 2.25.2 | Enemies find their way on wide plain grids; tests skip when a test-only package is missing |
| 2.25.1 | The start screen's AC counts armour and shield (chain mail + shield = 18, not 10 + DEX); fights wait for the ⚔ button again by default; a sword knocked away in a fight stays in the bag |
| 2.25 | Fights by the rules: faster enemies act at once, typed attacks (and /attack, /dodge) are rolled by the app and update the fight, you move on your own turn by clicking the lit squares, checks show their DC before the roll, one roll per reply and one check per round, adventure fights start by themselves |
| 2.24.1 | ↺ Restart: start a game over from the card's opening with the same character (full HP), keeping or deleting the old run |
| 2.24 | Painted battle maps: Calíope paints a map (Watabou style, grid lined up) for scenes and fights that have none, keeps it in the card, and can repaint a plain-grid fight mid-fight |
| 2.23.2 | The adventure's scene changes show under the reply (📍 Scene: Goblin Ambush) |
| 2.23.1 | Starts on the main menu (Settings: *Continue from the last played card*); the top bar fits narrow windows instead of spilling over the side panel |
| 2.23 | Bestiary: a folder per book (imports go to bestiary/<book>/, 📂 Open folder, filter by book); adventures: the story walks into the next scene by itself, and a **⚔ A fight!** offer under the reply starts the scene's fight in one click |
| 2.22.5 | The side panel's tab row scrolls sideways (mouse wheel, drag, or the ‹ › arrows); the open tab stays in view |
| 2.22.4 | The top bar no longer moves when the mouse is over the music controls; the game's title stays on one line (full name on hover) |
| 2.22.3 | Fix: the Status tab blanked the screen before the first reply; an error in one part of the screen no longer blanks the whole app |
| 2.22.2 | Fix: the app window froze at start (the F11 helper exposed the whole window to the page) |
| 2.22.1 | Big map pictures (20+ MB PNGs) are turned into WebP when uploaded |
| 2.22 | 🐉 Bestiary (Create monster, import stat blocks, fights use the sheets); Markdown books (headings and read-aloud boxes); the Status shows from the start; the window opens maximized, F11 full screen; the icon is back on the game window |
| 2.21 | Reputation as a system: the tracker names the event, the app gives fixed values (repeats count less, capped per reply); defined effects for each relationship level; the reasons in the People tab |
| 2.20 | Main menu with all your cards; loading screen and no black window (Caliope.vbs); 🔍 Find the grid on adventure maps (Foundry/Roll20-style), fights on the map's own squares, fog of war |
| 2.19 | The Muse researches a work on its fan wiki (📚 Research a work); 🔁 loop a song in the music controls; adventure Parts list |
| 2.18 | Adventures: import a published adventure (PDF or text) as scenes with read-aloud text, GM notes, checks with DC, enemies, treasure, XP and maps; the 📕 Adventure tab; fights on the adventure's map; a second route for an academy card |
| 2.17 | Sheet library: ready character sheets (D&D 5e, Pathfinder 2e, Tormenta20, Vampire V5, Call of Cthulhu, Cyberpunk RED, academy, slice of life) for the Status tab, per card or per game |
| 2.16 | Pictures: a new place is described in detail first (architecture, light, air, weather, people there; no more empty white backgrounds), and 🖼 on a reply paints that exact moment with the characters' saved looks and poses |
| 2.15 | Cards: what the player knows from the start, fixed facts, secrets (never handed out), story length and ending with THE END and an epilogue; ✨ Wishes for the story on the Sheet tab; the Aedo answers only what your character could know; The Hollow Crown rewritten |
| 2.14 | Group 1 of the playtest notes: never speaking for your character, the story language next to every message, reputation only from your actions, speaking modes under the text box (and `mestre,` questions), a first-model card on the home screen, summaries in the background, roomier card titles; each card has its own Pictures folder with 🔍 Search |
| 2.13 | Calíope runs its models itself (own models folder, LM Studio's copies moved in, LM Studio never opened), desktop and Start menu shortcuts, faster replies (story read ahead, card reminders read once, window moves in steps), your sheet in the chat fills the card's Status (📋 on any of your messages to read it again) |
| 2.12.3 | Engine: unloads LM Studio's models first, and falls back to a lighter start when video memory runs out |
| 2.12.2 | The black window hides while Calíope's window is open (messages in `backend\data\caliope.log`); the desktop shortcut starts it minimized |
| 2.12 | Beta feedback: the Aedo answers `/questions` outside the story, two memory slots for much faster replies, Load gets the engine by itself (no LM Studio), interactive tour, Calíope's icon on the window, the Sheet tab on every card, help popups stay on screen |
| 2.11.1 | Audit 2 fixes (see AUDIT.md): start names, Places in .caliope files, repeated place pictures, safer imports |
| 2.11 | The interface in English and Português (Brasil), switched in Settings or in the tour |
| 2.10 | A real app window (pywebview), and Calíope's own question boxes instead of the browser's "127.0.0.1 says…" popups |
| 2.9 | First-run tour, PC scan with the best model for it, Stheno offer, ✨ correct my text |
| 2.8 | The Muse adds characters to an existing card |
| 2.7 | Character boxes filled from the card (once), sheet from your first answer, pictures right before speech and on mood changes, Places with fixed pictures |
| 2.6 | Columns hide fully, no scrollbars, spell check, character notes (yours and the Aedo's), Personas, new characters from a picture folder |
| 2.5 | Narration voice |
| 2.4 | Daily backups and .caliope card files |
| 2.3 | Cantos, recap, map bag |
| 2.2 | The Muse |
| 2.1 | Card starts (routes), character preview, pictures from a folder, private R2 |
| **2.0** | **Calíope**: new name, violet and orange themes, API key, PixAI option |
| 1.12 | Browse this PC for models |
| 1.11 | The pixel-art icon |
| 1.10 | Audit leftovers: faster memory search, re-send undoes old results, upload limits |
| 1.9 | Collapsible sidebars, big pictures, the "met" fix |
| 1.8 | Story colours |
| 1.7 | Its own window |
| 1.6 | Resources and powers |
| 1.5 | The app does the counting: checks, shop, INFO block, quiet turns |
| 1.4 | Code audit: performance, security and fixes |
| 1.3 | World calendar with real time |
| 1.2 | Your world additions (player lorebook) |
| 1.1 | Models window (Hugging Face search, downloads, load and unload) |
| 1.0 | Built-in llama.cpp engine and the Windows program |
| 0.13 | Scene pictures |
| 0.12 | Jukebox |
| 0.11 | Combat with dice by code, battle maps, terrain and cover |
| 0.10 | Rulebooks with OCR, search and house rules |
| 0.9 | One-click `Play.bat` |
| 0.8 | Pictures beside messages, moods and the mood editor |
| 0.7 | Start screens, writing marks, time and weather, Aa menu, search, export, save points |
| 0.6 | Character card import with lorebook, big portraits, Status tab, Continue |
| 0.5 | Roleplay and Adventure cards, skills as add-ons, character looks |
| 0.4 | Speed and memory: pinned memory box, rounds window, reply length |
| 0.3 | Edit, rewind, delete and re-send messages |
| 0.2 | Backend and web interface |
