# Changelog

What changed in each version of Ukiwa, which was called Yomibento until 0.2.3.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- **Pick on screen** (Shift+F9, or the new button on the strip): the screen stands still, the texts on it light up, and a click reads one; drag a box to read only what is in it.
- The strip comes in five sizes, and its background goes down to almost clear.
- Where the screen shows through, the letters turn dark over a light screen and light over a dark one, with a fine edge.
- Lines say which game or program they were read in. In a browser only the browser's name is kept.

### Changed

- The strip's buttons are there only while the mouse or the keys are on it; three dots stand for them meanwhile, and the strip is smaller.
- Lines have a short date, and an eye with how often they were read. On a phone, removing and reporting stand at the side of the line.

### Fixed

- A text that was still changing when the picture was taken, as the turning messages of some games, is read again.
- Compound words such as 浮き輪 or 睡眠不足 are read as one word, and 一 is no longer taken for the long stroke at the start of a word.
- In vertical text, a last column of one or two letters stays with its speech, and fewer 。, 、 and small っ are lost.
- Small icons, as in a taskbar, show the yellow square with あ alone, which stays sharp.
- Added to the Dock or to a phone's home screen, Study shows Ukiwa's icon, also in the online copy.

## [0.3.1] - 2027-01-02

### Added

- **How much of the game shows through the strip** is yours to choose (背景 in the settings): a bar from solid to a little see-through, with a sample beside it. Letters, lines and buttons are always solid.
- **Keep the strip where you want it:** ここに固定 in its ⋯ menu. From then on it opens there, and the same menu sets it free again.
- **Two choices for each game or program** (アプリ別 in the settings):
  - **Open here:** yes, unless you say otherwise. Where you turn it off, also with このアプリを除外 in the ⋯ menu, the shortcut does nothing: no picture is taken and no window opens.
  - **Pause here:** no, unless you say otherwise. Where you turn it on, the game stands still while the strip is open.
  - You can choose before the strip ever opened in a game, from the programs that are open, and change it at any time. A choice also holds when the same game is started in another way.
  - Games in which a known anti-cheat was found are never paused, and the page says so. Still, an anti-cheat may take a program over the game for something else, and neither choice promises that it will not.
- **The strip works in games that hold the mouse (Linux).** Some games, often those played with the mouse or through Proton, keep the mouse for themselves, and the strip could be read but not clicked. Now, in those games only:
  - While the strip is open, the mouse and the keyboard are the strip's. The game hears neither, so you do not shoot or move by accident.
  - A click beside the strip gives both back to the game. The strip stays to be read, and the shortcut brings you back to it. **Esc** closes it.
  - Changing windows gives everything back, and so do Alt + Tab and the keys for the sound or a picture of the screen, which work as always.
  - Everything in the strip has a key: **← →** for the words, **Enter** for the card, **Space** to hear it, **S** to save, **T** for the translation, **Tab** for the buttons. Where a game does not let go of the mouse, the strip shows these keys.
  - Nothing is done to the game itself. This was tried with test programs under Proton, in KDE and in an X11 desktop. On Windows and macOS nothing changes yet.

### Changed

- **All the settings are in one place: オーバーレイ Overlay, in Study's settings.** The shortcut, the background, the size, the translation, the readings, the start with the computer and the choices for each program are there, and 設定 in the strip's ⋯ menu opens them. What you change shows in the strip at once, and everything you had set stays as it was. The strip's own settings page is gone.
- **No game is paused unless you turned it on for that game.** The strip does not ask any more, and the one switch for all games is gone. If it was on, the games you said yes to are still paused and no others. If it was off, none is.
- **Buttons in the strip and its notices are a drawing alone.** Rest the mouse on one, or reach it with the keyboard, and its name appears in Japanese with the translation under it.
- **A lighter strip.** Words have no boxes any more, only their coloured line, and the one you point at or choose stands out. The buttons are together under the text, and the menu and the list of texts open beside the strip and not over it.
- **The translation has a button of its own, あ→A,** always in the same place, which shows whether it is on. Opening the translation moves nothing of what is already there.
- **A shorter card.** The steps of a verb are in squares, one for each letter, so that you see what changes from one to the next. A verb with more than three steps shows them one at a time. The kanji one by one (漢字), the other meanings (意味) and the other words it may be (別の語) have a button each and are closed until you want them.
- **The strip opens by the text it reads, every time.** Moving it by hand counts for that reading only. If yours was stuck somewhere because you moved it once, it is free again after the update.
- **Long text opens small, at the sentence you point at.** On a web page, in a book or in a long message the strip reads only the sentence under the mouse, in about two rows, and starts with a whole word. That sentence is underlined on the page, and the strip stands above it, so that what you read next stays free. Over other writing nothing shows through the strip, whatever you chose for the background. **+** adds the next part, **−** takes it away, and the arrows go to the one before or after. On Wayland outside KDE the strip cannot know where the mouse is, and begins where the text begins. The short lines of a game are read as before.
- **In the middle of the text on a monitor that stands upright too.** The card goes beside the strip if it fits, and over or under it if not, without moving the strip or covering the game's text.
- **The number of lines in the strip has a drawing of lines beside it**, so that it is not taken for the size of the letters. The − and + beside it have new names.
- **Study looks flatter.** Buttons, cards and answers have an even, thin border instead of a thick one at the bottom, and the words of a line are written like in the strip: no boxes, a coloured line under each word.
- **Less text in the buttons of Study:** a drawing and short Japanese inside, and the translation small under it, in the letter chart and in the page to report a problem.
- **The line in the introduction is cut into words as in the strip:** 救ってくれない and か.
- **The three choices of how much help you get are the same size**, with the word at the same height in all three.
- **A whole word in かな practice says that it is a word**, where the letters あいうえお stood above it whatever the word was.
- **The logo is clearer at small sizes**, in the tab of the browser and in the task bar of Windows and macOS.
- **Ukiwa speaks of any Japanese on your screen,** and not only of games. Manga, sites, videos and other programs could always be read; now the app and its installers say so.

### Fixed

- **The logo is drawn right on Linux.** In the menu, the task bar and the window of KDE its yellow sheet was black.

## [0.3.0] - 2027-01-01

### Added

- **A page to download Ukiwa from,** in English and Portuguese: what it does, step by step, in the theme you choose, with a strip you can try. It asks nothing of other sites and keeps nothing about you.
- **A short introduction** for whoever opens Ukiwa for the first time: what it is, how much help you want, and the first word, read from a test line with the real shortcut and saved. Study and the overlay open together, in the language of your computer. You can choose the theme, light or dark, from the first screen, and skip the rest at any time. Whoever already used Study does not see it.
- **One line installs Ukiwa on Linux,** from a terminal and without an administrator's password. It fetches the same AppImage as the download button, checks that it arrived whole and has it install itself. Run it again to update; with `--remove` it takes Ukiwa away and leaves your words.

### Changed

- **Yomibento is now called Ukiwa**, with a new logo. An installed copy updates itself as before, and your words, settings and shortcut stay as they are: only the names and icons you see are new. The commands are still `yomibento` and `yomibento-study`.
- **A new look.** The octopus and the lunch box are gone. The strip over the game is lower without them, and Study has new drawings, all in one style, where a page is empty or something went wrong. The usual theme has the blue and yellow of the new logo.
- **Light, dark or like your system:** choose it for Study under **Settings → 色 Theme**. The online copy takes the choice too. Until you choose, Study goes on following the system.
- **How much help you get is three choices now, not four,** each shown with a real word: 勇者 with kana and romaji, with kana, or alone until you click. Choosing one in Study sets the strip over the game too. Whoever had “Fluent” has “Only when I click”, which was “Advanced” and did the same.
- **The shortcut is Shift + F8 in a new installation,** two keys next to each other. Yours stays what it is if you already had the overlay, which offers the new one once (not on a Mac, where F8 is also the key for music).
- **Pressing the shortcut again reads the next line.** With the strip open it looks at the screen once more: new text is read at once, and only when nothing changed does the strip close.
- **Only the window in front is read.** Text in other windows beside your game no longer gets in the way. If there is nothing to read in it, a button reads the whole screen: 全画面, which is also in the strip's ⋯ menu. On Wayland outside KDE the whole screen is read, as before.
- **保存 has a disk instead of its translation,** in the strip and everywhere in Study, and becomes ✓ 保存済み at the same size. In Study its name in your language appears when you point at it, and screen readers say it.
- **The steps of a verb say whom it is done for:** 救ってくれる is “rescue (for me)” now, no longer the same as 救う.
- **Pausing is decided game by game.** With the option on, the strip asks once in each game whether to pause it, and until you say yes the game goes on. No answer is a no, and the strip's ⋯ menu changes it. So an online game is never paused because of an offline one. If you had the option on already, you are asked once in each game too, and a game with a known anti-cheat beside it is never paused.
- **If another program has the shortcut, the overlay says so** when it starts, with a button to choose another.
- **かな teaches before it asks,** for whoever wants all the help there is. Each letter is shown first, with its sound and what that sounds like, and asked only then. あいうえお comes first, then かきくけこ and so on, a row when the one before it is learned. Short words like いえ come in as soon as you know their letters.
- **The hints for the kana are new.** They say what a letter sounds like, in English or Portuguese. The old ones, of which nobody knew who had written them, are gone.
- **The theme Tako is now called Azuki**, with the same colours. Whoever uses it keeps it.
- **A licence that keeps Ukiwa open.** It is now the GNU AGPL, version 3 or later: you can still use, share and change the program for free, and whoever passes on a modified version must share its source too. Versions up to 0.2.3 stay under the MIT licence. Study has a link to the source code in **Settings → 出典 Sources**.

## [0.2.3] - 2027-01-01

### Changed

- **New recordings of all the kana.** One person says all 104, at the same volume and without silence around them. The old ones are gone: one had a licence that does not allow every use, and nobody knew who made the others.
- **Credits for everything**, with links, in **Settings → 出典 Sources** of Study: dictionaries, example sentences, voices and the rest.
- **The automatic translation says what it may be used for.** Its makers allow research only, not commercial use. You can leave it out when you install Yomibento on Windows or Linux.

### Fixed

- **A single kana can be understood with every voice.** It is always the recording now; words and lines keep the voice you chose.
- **Kanji have their Japanese form on Linux.** On some computers the Overlay drew 海 and hundreds of others as they are written in Korea.
- **The bar at the bottom of a phone** no longer touches the round corners of the screen, which cut the chosen tab on an iPhone.
- **On GNOME, the installer can set any key as the shortcut.** It kept only the last letter of the name. The usual shortcut is still Ctrl + Alt + J.

## [0.2.2] - 2026-12-31

### Added

- **The keyboard of Study writes kanji.** Write in kana, on its keys or in romaji, and choose the word above them, as on a phone: ねこ gives 猫, たべました gives 食べました, and a short sentence comes out whole. It has 、。？！ too.
- **The online copy updates itself.** When you update Yomibento, the copy on your own server gets the same version within a few minutes. This starts with the next version: to have 0.2.2 there, build it once more by hand.
- **The kind of word on its card**, in the Overlay and on the Lines page: 名詞 noun, 動詞 verb and so on, in the color that underlines the word.

### Changed

- **The menu of Study is always the narrow one**, which leaves more room for the page.
- **The keyboard button is filled in** while the keyboard is open.
- **A missed letter in the kana chart** is marked by its red background alone.

### Fixed

- **A wrong word or an error could come from the dictionary** when a page asked it several things at once.
- **The arrow of the back button** stays in the middle when you point at it.

## [0.2.1] - 2026-12-31

### Added

- **Report a problem.** A flag beside the translation in the Overlay, and on each line in Study, opens a page to tell what is wrong: a translation, a word, a sound, or text that was not read. You need no account, a picture of the game is up to you, and nothing is sent before you press Send.
- **Copy a line**, in the Overlay and on the Lines page of Study. Text you select there with the mouse now comes out clean, without the small readings.
- **Study is back on the bar of the Overlay**, as a book. The Overlay closes when Study opens.

### Changed

- **Fewer words on the buttons.** Edit, remove, undo, back and others are icons, with their name when you point at them, and they move a little when used.

### Fixed

- **The menu of Study no longer scrolls** in a low window.
- **The figures of today** on the Practice page fill the width of the window.

## [0.2.0] - 2026-12-31

About 23 MB more to download, for the reading of comics and drawn letters.

### Added

- **Listen to the whole line.** For games without voices, a loudspeaker reads the line aloud, in the Overlay and on the Lines page of Study.
- **Five voices to choose from.** Four women and a man, in **Settings → 声 Voice** of Study. The Overlay speaks with the same one.
- **The steps of a conjugated word.** A form such as しなかった is taken apart down to the word in the dictionary, each step with its meaning and its sound.
- **A card for the word you click.** It opens beside the text, which no longer moves or grows.
- **− and + take a line away or add the next one.** A long text comes up to three lines at a time.
- **Drawn letters of comics and pictures are read**, and very large ones too.
- **The name of who speaks stays out of the translation.** It is told apart over the text, under it, or before it as in カイン「…」 of older games.
- **The online copy shows its version.**

### Changed

- **The Overlay is as wide as its text** and opens over or under it instead of in the middle of the monitor. Its buttons keep their place.
- **It takes the same share of every monitor**, from 720p to 4K.
- **Study is in the … menu** of the Overlay. Click the number between the arrows for the list of texts.
- **Spaces and line breaks are kept** as they are on the screen, in the Overlay and in Study.
- **The Lines page keeps what you used**, not every text you step past, and each passage once. Lines that were there several times are joined.

### Fixed

- **Titles and menus are found more often.** Letters and whole lines went missing in many games. A reading takes up to 0.3 s longer.
- **Pixel letters are read better.** アイテム could come out as アイ行ム.
- **Lines stay together.** The last line of a passage, a line with a wide space in it and the lines under a ＊ could come apart.
- **A word cut short by a small っ is one word**, and いける after a verb with に is taken for 行く.

## [0.1.1] - 2026-12-31

Version 0.1.0 cannot update itself: install this one by hand, one last time. Your words stay.

### Added

- **Study installs new versions.** It looks once a day and tells you, or installs them when you close it. Choose in **Settings → 更新 New versions**, where you can also turn it off.
- **Choose the shortcut with one click.** Click it in the settings of the Overlay or of Study and press the new keys. On KDE and GNOME you no longer need the system's keyboard settings. On Sway and similar the shortcut stays in their configuration.
- **Start with the computer.** The Overlay and Study can each open when you turn the computer on.
- **Study is one click from the game.** A book on the strip opens it.
- **700 example words for the kana.** The hint shows one word with the letter, with arrows to the others, and you can save the word. The letters also come in a more varied order.
- **Lines as a list or as a grid.** In a wide window, two lines fit beside each other.
- **The online copy says words too.** And when the voice is missing, Study tells you.

### Changed

- **One theme, language and level everywhere.** What you choose in the Overlay, in Study or in the online copy counts for all three; the latest choice wins.
- **The Overlay reads the monitor you are using.** The strip opens where the text is, and you can drag it to another monitor. The setting for the monitor is gone.
- **"si" is asked again as "shi".** Other spellings, such as si, ti and hu, are neither right nor wrong: the practice shows the usual one and lets you type it.
- **Every theme has the octopus**, Plain too.

### Fixed

- **Icons are no longer read as words.** Symbols on the screen, such as those of a chat window, could show up as Japanese words.
- **Pages stay still.** The kana hint, the side menu and the scrollbar no longer push anything around.
- **The Overlay finds Study when opened from the application menu.** Before, words could stay silent there.
- **On a Mac with two monitors, dragging the strip works.** The Overlay got the positions of the monitors wrong.

## [0.1.0] - 2026-12-30

The first version: the Overlay, which reads the screen and explains Japanese over any game or window, and Yomibento Study, which keeps your words and helps you remember them. For Windows, Linux and macOS.

[Unreleased]: https://github.com/betoweber/ukiwa/compare/v0.3.1...HEAD
[0.3.1]: https://github.com/betoweber/ukiwa/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/betoweber/yomibento/compare/v0.2.3...v0.3.0
[0.2.3]: https://github.com/betoweber/yomibento/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/betoweber/yomibento/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/betoweber/yomibento/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/betoweber/yomibento/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/betoweber/yomibento/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/betoweber/yomibento/releases/tag/v0.1.0
