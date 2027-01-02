# Contributing

A merge here reaches players at once, so a person reviews each mod first. The [README](README.md) has the steps and every format:

| | |
|---|---|
| A mod whose files are here | [Adding a hosted mod](README.md#adding-a-hosted-mod) |
| A mod on your own page, such as GameBanana or Nexus Mods | [Listing a linked mod](README.md#listing-a-linked-mod) |
| An update | the same files, with a higher version |
| Taking a mod out | [Withdrawing a mod](README.md#withdrawing-a-mod) |

Questions, and mods you are still working on, are welcome in #mod-dev on [our Discord](https://discord.gg/AHdrBzVWJs).

## The one hard rule

Nothing that came out of the game goes into this repository: no game files, models, textures, sound, tables or texts, whole or in part.
[Patches](README.md#patches-of-the-games-files) hold only what the mod adds or changes. That goes for issues and comments too, and so do links to copies of the game
or to files dumped from it. A linked mod's own page is fine, and so are your own screenshots of the running game.

## What is taken

- Mods that work in XCX Recomp and do what their page says.
- Your own work, or work you may share. A linked mod needs its author's OK, and their name.
- No DLL, SO or other native code. A [`.wasm`](README.md#a-webassembly-module) comes with its source.
- Nothing that harms players: no hidden behavior, no damage to saves beyond what its page says, no ads, nothing that gets around the sandbox.
- Nothing hateful, and no sexual content or nudity.

Cheats are fine in the category `cheats`. Taste, or another mod that does the same, is no reason for a no. Some kinds of mod can't be listed
before a release that runs them; the README says which.

## Your pull request

- One mod for each, with only its `mods/<id>/` folder, or its `links/<id>.ini` and pictures. You don't need Git: GitHub's website can make the fork, add
  the files (**Add file**) and open the pull request. Save texts with LF line endings; the check says when one has others.
- Leave out the three `index` files. A maintainer adds them just before the merge.
- A new mod names your GitHub account as its [`owner=`](README.md#who-may-change-a-mod).
- Try the mod in the game first, and say in which version.
- Leave **Allow edits by maintainers** on.

The check reads your files and runs none of them. When it fails, its log names the file and what is wrong.

## Licenses

This repository's tools and texts are [MIT](LICENSE). **A mod's license is its author's own**, goes for its files alone, and stands in its `info.ini`, or on the page of a linked mod. Pick one
that lets this repository share the files. Name code and art by others, with their license, in the mod's README.

## Made with AI

AI help is welcome. You answer for the result: read it, run it, and be able to say what it does.

## Changing the tools

One topic for each pull request, with tests in `tools/*_test.py`, and no mods in the same one. If `python tools/build_index.py`
then writes other lists, commit those too: here they belong in the pull request. A maintainer may then
send it on from a branch of their own, with your commits. Released versions of the game and of XCX Setup read the lists, so a
change must not break those.

## Hidden comments

Fake fixes with malware behind them are often posted as comments, so some are hidden automatically, unless GitHub lists their author as a collaborator or
contributor here:

- a comment with a command that downloads and runs code
- a comment by an account under 30 days old in a thread somebody else opened, when it comes within the thread's first hour, or has a file or a link to
  another site or project

Nothing is deleted, and a maintainer can show a comment again. If your account is new and you want to show that a mod is yours, open an issue of your own with the
form **My work, or taking my mod out**.
