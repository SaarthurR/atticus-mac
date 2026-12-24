# How Atticus is built and released

For everyone who changes Atticus, people and AI agents. This file is published with every release, so it must stay fine for users to read.

## The flow
1. **Work happens in the private repository.** Every branch and pull request goes there. The public repository, `atticus-mac`, only gets finished releases.
2. **A pull request merges when `regressions` is green.** Then that code is on private `main`.
3. **Saarth's own app is built from private `main`** with `./build.sh`, and updates from there. It gets each change before users do, so problems show up there first.
4. **A release is one commit with a copy of private `main`, minus the private files, pushed to the public `next` branch.** All the checks run on it. `next` is permanent: never delete it or force-push it.
5. **When every check on `next` has passed, public `main` moves to that exact commit.** Never squash, merge or rebase it: checks belong to the commit, and installed copies only move forward. GitHub refuses a commit whose `regressions` check hasn't passed.
6. **Users' apps update from public `main`.** Any commit there makes every copy rebuild, so changes to tests or docs wait for the next real release.

If a check on `next` fails, fix it in private and push another commit to `next`. A change made only in public is lost, because the next release replaces the whole tree.

**Private files** are the ones `.gitattributes` marks `export-ignore`: instructions for AI agents. A script makes the release commit without them, and `regressions` checks both sides. In private it proves that every change could be released. In public it fails if a private file got in.

## What runs where
| Check | Private pull requests and `main` | Public `next` | Why |
|---|---|---|---|
| `regressions` (`./check --all`, Linux) | Yes | Yes, required | Quick and cheap |
| `Mac build` (Apple silicon and Intel) | No | Yes | Mac runners are free only in public repositories |
| `Mac by hand` (does the Swift compile, plus the tests you name) | Only when someone starts it | No | Unfinished work must not be public, and private Mac time is limited |
| `Mac tests` (real windows, clicks and pictures, in three parts) | No | Yes | The same. They replace the full VM run |

`regressions` runs on Linux and never compiles the Swift app. A Swift mistake can therefore pass a private pull request and first fail on `next`, so run `Mac by hand` on a Swift change before merging it.

A Mac job that ends with "not acquired by Runner" means GitHub had no free Mac. Run that job again.

## Cost: always zero
- Every Mac job that starts on its own skips the private repository: `if: ${{ !github.event.repository.private }}`.
- `Mac by hand` is the one exception. The private repository gets about 190 free Mac minutes a month, shared with the Linux checks. When they run out, `regressions` stops too, so start it once per change, with only the tests that change needs.
- Use standard runners only, never `-large` or `-xlarge`.

## What compiles, and when
Compiling is the only slow, hot part of an install, so nothing compiles unless its source or the compiler changed.

| Change | `./build.sh` compiles |
|---|---|
| `atticus.py`, `ui/`, tests, docs | Nothing. It copies the compiled app and signs it again |
| `Atticus.swift` | That one file |
| `Voice/`, or a new version of Apple's tools | Parakeet, or both programs |

- `ATTICUS_COMPILE=1 ./build.sh` compiles everything anyway.
- When Atticus updates itself, it compiles at low priority on the cooler cores.
- On a normal Mac, `./check` checks the types in `Atticus.swift` only when that file changed, and doesn't compile test programs it isn't allowed to run. `Mac tests` compiles and runs them on GitHub.
- Group Swift changes into one merge. Each separate one costs Saarth's Mac a compile.

## Trying unfinished Swift on a Mac
Start `Mac by hand` in the private repository. It stops after 20 minutes at most.

```
gh api -X POST repos/SaarthurR/atticus/actions/workflows/mac-by-hand.yml/dispatches \
  -f ref=main -f 'inputs[branch]=my-branch' -f 'inputs[tests]=tests.test_updater tests.test_native'
```

Add `-f 'inputs[build]=true'` to build and sign the whole app too. That takes several more minutes, so use it only when `build.sh` or `Voice/` changed.

## Before you push
- Run `./check` once when you finish editing. While fixing, rerun only what failed.
- Never skip, delete or loosen a test to make it pass. If a test is wrong, say so in the pull request.
- Every test must also pass when run alone.

## Several agents at once
- One task, one branch, one worktree, started from the newest `main`. Never edit in the main checkout.
- Look at the open pull requests first. If one already changes the same code for the same reason, build on it or wait.
- Merge one pull request at a time. Whoever is second merges `main` into their branch and runs the checks again.
- One agent owns a release from start to finish. Nobody else pushes to `next` or public `main` until it is out.

## Tests that need a Mac's screen
Tests that open windows, click or take pictures refuse to run on a normal Mac, because they would take over its screen. `Mac tests` runs all of them on GitHub's Macs, so no local virtual Mac (VM) is needed.
- They run when a commit reaches public `next`, not on private pull requests. For a risky window change, don't wait for release day: push a candidate to `next` early and read the result there. Only the agent that owns the release does this.
- A test that fails is tried once more, alone, and the log says so. One that fails twice fails the run.
- Two tests are skipped there, as they were in the VM: `test_live_transcription` needs a Whisper server and its large speech model, and `test_cpu_cost` is a benchmark that only runs when asked for. If you change Whisper dictation, dictate a sentence in the installed app.
- `.github/mac-setup.sh` makes the runner behave like a user's Mac. It changes system settings, so it refuses to run anywhere else.
- Never start the old VM on Saarth's Mac, and leave its off switch set.
