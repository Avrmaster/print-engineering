---
name: build-book
description: Make the assembly instruction of a multi-part machine (a build book, LEGO style - step pictures in 3D, the parts and the tool move) and prove it with the assembly gate - a simulation that puts the model together step by step with real screws, a real screwdriver and a soldering iron. Use when asked for an assembly manual, build steps or a build book, when the order of assembly is in question, when a screw cannot be reached or a part does not go in, before the first build of a new assembly, after a change of any part or fastener of a machine that has a book, and when `gate.py assembly` reports findings.
---

# The build book and the assembly gate

Six gates can pass on every part and the machine still does not go together: a cheek is already screwed on when the piece
behind it has to go in, a gear stands in front of a lock screw, an L key is the only thing that fits. The build book is
the order of assembly written down once; the assembly gate plays exactly that order on the real meshes.

**Two hard gates.** (1) `gate.py assembly`: every step must be possible. (2) `gate.py assembly-book`: no book is written while
gate 1 has an open finding, or judged another plan or model than the current one. Neither has a switch.

## Make one

1. In Fusion, the document open and saved, everything in its assembled place: every part visible, **every screw, washer, nut,
   dowel, bearing and heat-set insert as a body**, named with its standard (`M3x10 DIN 912 ...`, `insert M3x4x5 ...`, `washer M3 DIN 125`).
   A fastener that is not in the model is not checked.
2. Write `assembly/steps.json` (format: the head of `tools/assembly/asm_plan.py`). One action per step, in the order of the
   hands. Name what is already there (`on`), what the step brings (`add`), what fastens it (`with`), as globs of body names.
   - **Bench first.** Anything that can be joined outside the machine is its own step without the machine in `on`. Most
     blocked screws are cured by this.
   - What closes a space comes after everything inside it.
   - A part the step only shows, not joins, is left out of `on`: what stands in `on` and `add` counts as built.
   - `into`: the direction a part moves in, only where the text names one. `fits`: what snaps or is pressed, with a reason.
     `joints`: what a person can turn by hand to get at a screw. `ignore`: bodies of a neighbour machine.
3. `gate.py assembly --export` (`--export` reads Fusion again: needed after every change of the model; seconds). Work the findings, below.
4. `gate.py assembly-book` writes `assembly/book.html`, one file: 3D pictures where the parts come in the way the gate found free
   and the screws go in with the tool that reaches them, chips with the hardware and the tools of each step, the insert table.
5. Look at the pictures. The gate proves a step is possible, not that the text is right.

A project with a book of its own (its own pictures, texts) keeps it: write the plan (`format` 1, see `asm_plan.make`) from the
same source as the pictures, name it in `gate/settings.json` `"assembly": {"plan", "refresh"}`, take the checked motion with
`asm_view.play()`, the player from `viewer.html`, and call `asm_gate.verdict()` before writing the page.

## What is simulated

Each step is taken apart in reverse, with everything built so far standing there:

- **A part** leaves straight (exact, over the whole silhouette, to infinity), else by slides and small turns.
- **A screw**: the way of its head and shank out of the hole, then a tool on the head, in the order of `rules/assembly.json`: power
  driver with a 50, then a 100 mm bit; hand hex driver; ball end up to 25 deg; L key with 70 deg of swing. Joints may be turned by hand, if nothing collides.
- **A belt** comes off its pulleys along their axis. **An insert**: a soldering iron from either end, into the bare part.
- Bookkeeping: every body is in a step, nothing is used before it is there, nothing stays on the bench, a screw does not come before what it holds.

**Not simulated**, say so in the report: hands and fingers, wires, how a belt bends, weight, sight, torque. The tool sizes are
assumptions until the owner measured theirs: `gate/settings.json` `"assembly": {"rules": {"tools": {"power_body": {"r": 20, "len": 130}}}}`.

## Findings and their fixes

| Code | Means | Fix, in this order |
|---|---|---|
| `play_overlap` | in the picture something goes through something: a bug of the motion, or a way the gate let through | never accept it; look at the two parts, then `asm_play.py` |
| `part_blocked` | the part has no way in | an earlier step; a unit on the bench; then the model |
| `screw_blocked`, `tool_none` | the screw or every tool runs into something | an earlier step; the bench; turn the screw round; then the model |
| `tool_l_key`, `tool_ball`, `tool_hand` | it goes, but not with the power driver | an earlier step, the bench; else a named exception |
| `belt_blocked`, `hardware_blocked` | a belt, washer, nut or dowel cannot get in | an earlier step |
| `iron_blocked` | the iron does not reach the insert | the insert from the other side; more room; a longer, thinner tip as a named exception |
| `not_joined_yet`, `screw_early`, `floating_screws` | the order uses what is not there or not fastened | correct `on` / the order |
| `screw_length` | the screw body is not as long as its name says (length + head) | draw it at its real length, then see what its end meets |
| `part_in_no_step`, `hardware_in_no_step`, `left_on_bench` | forgotten | add it to a step |

**Fix the instruction before the model.** Try the other order in a copy of the plan and compare the tools the screws get; a step moved to the
bench often turns five awkward screws into five easy ones. Change a part only when no order works.

Exceptions are named, never a rule: `"accept": [{"steps", "parts", "codes", "why"}]`, with who decided it. Parts that stand assembled already:
`"built": [{"steps", "why"}]`: their findings are printed as `BUILT ALREADY` and do not fail. **Tell the owner all of them**, accepted and built too.

## Trust it only after it failed

Before the first PASS of a new machine counts, give it an order you know is wrong (the last cover first) and see `part_blocked`. A
clean first run on a new project means the plan is loose as often as it means the order is good: check that the number of screws in
the report is the number in the model, and read the `NOT CHECKED` lines.
