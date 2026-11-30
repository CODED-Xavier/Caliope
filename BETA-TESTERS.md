# Calíope: guide for beta testers (3.15.0)

Thank you for testing! Calíope is a roleplay app that runs **entirely on your PC**: an AI game master (the **Aedo**)
plays stories with you. No account, no subscription, and your games never leave your computer.

## 1. Install (once)

You need Windows 10 or 11, about 10 GB of free disk space and ideally an 8 GB graphics card (RX 580, GTX 1070,
RTX 3060…). With 6 GB use a smaller model; with no graphics card it works, slowly.

1. Install **Python 3.12** from <https://www.python.org/downloads/> and tick **Add python.exe to PATH**.
2. Install **Node.js LTS** from <https://nodejs.org/>.
3. On the project's GitHub page: green **Code** button → **Download ZIP**. Unzip it to a simple folder (not OneDrive).
4. Double-click **`Play.bat`**. The first time takes 3 to 8 minutes. If Windows warns, *More info → Run anyway*.
5. In Calíope: **Models → Find more**, pick the model it recommends for your PC (8 GB card: Stheno 8B `Q4_K_M`),
   **Download**, then **Load** in *My models*. The dot at the bottom left turns green.

## 2. Update without losing your saves

Your games live in **`backend\data`**. Keep that folder and you keep everything.

- **If you installed with git:** close Calíope, `git pull`, run `Play.bat`.
- **If you installed from a ZIP:** close Calíope, download the new ZIP, unzip it to a **new** folder, then copy
  `backend\data` (and `engine`, to skip a download) from the old folder into the new one. Run `Play.bat`.
  Don't delete the old folder until the new one shows your games.
- Coming from 2.x: the first start of a 3.x version copies your saves to `backend\data\backups\before-3.0.db`. The tabletop
  (D&D) mode is gone; old adventure games open as stories.

## 3. Your first game

1. **＋ New game**, pick a card (or **Import a card** for a `.caliope` file someone sent you).
2. Choose a start if the card has several, fill in **Who are you?**, and **Start the story**.
3. Write. `"speech"`, `*action*`, `'thought'` (only the Aedo knows), `/question to the Aedo`, `/roll 1d20`,
   `/wait 2 hours`. Or pick **Speak · Act · Think · Ask the Aedo** under the box.
4. The right panel has six tabs: Sheet (with Bag and Dice), People, Journal, World, Arsenal, Notes.
5. Fixing the story: `/fix Aria is the Saintess` keeps a fact for good; `/correction …` rewrites the last reply.

## 4. What to test (roleplay)

- **Speed:** how long until the first word, on opening a game and during play? (Under a reply, *📏 Prompt* helps.)
- **Memory:** after 30+ messages, does the Aedo remember what happened? Close a **Canto** and keep playing.
- **Coherence:** wrong names, invented family ties (is there a ⚠ warning?), the Aedo speaking or acting for you.
- **Fixed scenes** (cards with a scripted start): do they fit your character, one step at a time?
- **Sheet:** do EXP, resources, money and relationships change when the story says so, and only then?
- **Sheet from lists** (cards with stats and levels): are the lists right on the start screen and in the Sheet tab?
- **Who is in the scene:** does the **In the scene** line match the story? Correct it with ✕ and **+**.
- **Fights** (cards with stats): in the **Fight** box of the Sheet tab, try **Challenging** and **Dice**. Does the story
  follow whether the hit was blocked or landed?
- **Track by code** (Settings, on by default): does it miss or misread what happened to attitudes, promises or EXP?
- **Summary and chapters:** the app writes them itself now. Are they useful, and does the Aedo keep to them?
- Portuguese: anything still in English on screen.

## 5. If something goes wrong

| Problem | Try |
|---|---|
| "Cannot reach the model server" | Models → *My models* → **Load**. |
| Model fails to load (out of memory) | Settings → context window 6144, or GPU layers 28. Close games. |
| Very slow | Reply length: Short; keep *Skip tracking on quiet turns* ticked. |
| `Play.bat` closes at once | Reinstall Python with *Add python.exe to PATH*. |
| Screen goes blank | Send a screenshot and `backend\data\caliope.log`, then reopen. |

## 6. How to report

Send: **the app version** (Settings shows it, e.g. 3.15.0), what you did, what you expected and what happened, a
screenshot, the last lines of **`backend\data\caliope.log`**, and your graphics card and model
(e.g. "RX 580 8 GB, Stheno Q4_K_M").
