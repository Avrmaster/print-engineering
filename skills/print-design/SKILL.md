---
name: print-design
description: Design rules for parts that will be 3D printed on an FDM printer. Use when deciding a part's shape, print orientation, tolerances, press or sliding fits, heat-set inserts, screws, or strength, when planning test prints, and when a printed part comes out flawed.
---

# Designing for the print

Read the project's `DESIGN_RULES.md` first, and cite the rule behind each decision. It outranks this file: its numbers come from that printer.

A deterministic check of a rule lives in the `gate` skill (today: heat-set pockets only). What it checks is decided there; this skill is the design advice.

## First: does it already exist?

For a common object, search Printables and MakerWorld before modelling, and report licences. Model it when the user wants their own or the fit is specific.

## Print-friendly by default

Every shape you design is meant to print well without supports, unless the user says otherwise:

- No downward face steeper than 45° from vertical, and no hanging parts. Slope or chamfer at 45° instead.
- If a side clearly has to go on the bed (a flat mounting face, a tile side, a flange), orient for that from the start. Do not model first and pick the orientation afterwards.
- Taking on a support, an overhang or a bridge to match a look or a reference is a trade-off. Ask the user first, saying what it buys and what it costs.

On custom parts a 45° slope almost never matters to the function, but it does improve the print. So 45° wins unless the user chooses otherwise.

## Support or separate part: the user's choice

A small separate printed part (a seat ring, a spacer, a shim) is not automatically better than a support, and a
support is not automatically worse. When a **functional** face (a bearing seat or stop, a datum or mating face, a hook,
a snap) does not print without a support, you do not choose. Show the user, side by side:

- **A, a support:** the part as it is, a slice picture with the support marked, its size, how it comes off and what
  the face will look like. If chosen: a named exception with the user's words (the `gate` skill).
- **B, a separate part:** both parts in their print position, sizes, how it fastens, and how it is not forgotten in
  assembly. Count it as a cost: one more part to print, store and fit.
- **C, a change of shape** (a 45° cone, a chamfer, another print side) when there is one, with its price named
  (for example: a bearing on a cone touches a narrow band and may settle).

Add one line of recommendation; the choice is the user's. Gather all such places of one pass into one question with
pictures, after the rest of the pass is done, and hold those parts back until the answer.

Without asking, use only tricks that change neither the function nor the number of parts: a teardrop on a horizontal
hole, a 45° chamfer on a face nothing touches, a sacrificial layer over a heat-set pocket, a 45° roof. A separate part
or a support that is already there and was never chosen this way is shown with the same A / B / C pictures the next
time its part changes.

Why: in one project two bearing seats became loose thin rings, the agent's own pick to avoid a support; the owner
removed them ("Я хочу щоб мені пропонували це explicitly, із фотками").

## Order of decisions

1. **Print orientation first.** One flat bed face, nothing below it. Small features rise from the bed side, never mid-height on a wall.
2. **Load direction.** Lay layers along bending members. Never put tension across layers.
3. **Then the shape.** Use the free space for strength, in one solid piece. Count the screws: at least 4 on any joint that carries torque or tipping.

Surfaces that must be accurate go on the bed or face up.

## Overhangs

- Use **45°** chamfers on downward faces.
- Two 45° faces sloping different ways meet in a shallower edge, which the slicer supports. Check edges, not only faces. This is why a pyramid under a square corner looks faceted and prints worse at its ridge: a rounded outline with a taper or loft gives one smooth surface. A loft is fine when its steepest line, usually at a corner, is still 45°. Set its height from that line.
- Where a rounded part meets a sharp part above it, the sharp corner hangs out past the round one: a small overhang. Give both the same corner radius.
- Bridges up to about 6 mm.
- Do not change a part that is already exported or printing just to fix an overhang, unless asked.

## Starting values

Measured on one Bambu P2S with a 0.6 mm nozzle. Treat them as a first guess, and replace them in `DESIGN_RULES.md` once measured.

| Feature | Start with |
|---|---|
| Hole sizes | model nominal; slicer X-Y hole compensation 0.125 |
| Wall between one and two line widths (a thin sleeve round a bore) | per-object `wall_generator = arachne`; classic walls lay two full lines into it and the bore closes (a 3.9 bore in a 0.875 wall measured 3.6) |
| Sliding fit, printed on printed | 0.25 per side PLA, at least 0.4 per side PA6-CF, in the print plane only |
| Minimum wall | 1.5 mm; hole to edge 1.5 mm |
| Narrowest face | 1.2 mm |
| Plastic under a screw head | 5 mm |
| Counterbore | head + 0.5 to 2 mm: pick a longer screw, do not sink the head |
| M3×4×5 heat-set insert | Ø4.4 × 1.5 lead-in, then Ø3.6 to 6.5 deep, under a Ø7.5 × 0.54 melt relief; open on a top face (see Heat-set inserts) |
| Pegs into Ø2.2 holes | Ø2.0 |

Prefer hex-socket screws in standard lengths, and few of them.

Read bought-part sizes off their models, then **measure the real part**: vendor CAD can be off by a millimetre, and that one number decides a fit. A hole of Ø4.0 in a model means M4.

Scaling a model must hold its interfaces: scale the body, and keep screw bosses, bearing seats and magnet pockets at their real size.

## Copying an existing part

When the job is a replica of a real part:

1. **Measure before modelling.** Photos against a ruler are about 5 % off when the ruler and the part are at different heights; use them for shape, a caliper for numbers. Ask for one caliper value per part rather than guessing.
2. **Ask with pictures.** Draw numbered arrows and circles on the user's own photo of the part, with a line per number saying what to measure. Answers then come back as a numbered list, with no doubt about which edge was meant.
3. **Record each number with its source** (caliper, photo, owner) in the project, and keep a separate list of where the copy deliberately differs and why: a bed that is too small, a screw that can't be bought.
4. **Compare every part with photos of the original**, one part at a time, from renders that show the whole part. Check each claimed difference again before acting on it. Small things hide here: an opening filled in, a bowed edge modelled straight, a rib a third of its real height.

## Heat-set inserts

Measured on M3×4×5 inserts (knurl Ø5.0, plain pilot band Ø4.2, length 4.0) in PETG-CF on a Bambu P2S, slicer X-Y hole compensation 0.125. The datasheet hole (Ø4.4) is too big once the slicer compensation is on.

| Pocket, as modelled | Printed (≈) | Result |
|---|---|---|
| straight Ø4.4 | Ø4.65 | holds almost nothing: pulled out by hand with a screw |
| straight Ø3.7 | Ø3.95 | grips well, but the insert goes in tilted |
| Ø4.4 × 1.5 lead-in + Ø3.6 | Ø4.65 / Ø3.85 | grips and goes in straight: **use this** |
| Ø4.4 × 1.5 lead-in + Ø3.4 | Ø4.65 / Ø3.65 | too tight: displaced plastic bulges into the insert's thread |

- **The sizes live in one place:** `POCKETS` in `${CLAUDE_PLUGIN_ROOT}/tools/fusion/insert_pockets.py` (vendored to `fusion/tools/` in a project). Projects use them and do not copy the numbers; a project writes its own value in `DESIGN_RULES.md` only when a print on its printer measured otherwise. The same file cuts new pockets (`cut`), converts old straight ones (`plan`, `convert`) and checks them (`audit`).
- **Pocket:** a lead-in a little over the pilot band (Ø4.4 for a Ø4.2 band), about as deep as that band, so the cold insert stands straight before it melts in; then a hole well under the knurl for the rest of the depth. Never a lead-in as wide as the knurl: the knurl grips nothing there.
- **Depth:** insert length + about 2.5 below the relief floor, so the displaced plastic and the screw tip have room.
- **Melt relief:** a shallow counterbore (Ø7.5 × 0.54 for M3, three layers) on the face the mating part lands on. The ring of plastic the insert pushes up stays in it instead of holding the mating part off. The insert ends flush with the relief floor. **Every pocket gets one**, also pockets converted from an older size (`convert()` changes only the hole, so check with `audit()`'s `no_relief` and add them with `relief()`). Where Ø7.5 leaves less wall beside it than the rule `inserts.wall_at_relief` asks, use Ø6.5, then Ø5.9 × 0.9 deep (0.54 there has no room for the melt); where none fits, move the pocket or grow the part. Always a cylinder, never a cone. Room beside the knurl at least 6 mm³ (`rules/heatset.json`).
- **Wall:** the plastic round a pocket meets the wall target of the rule `inserts.wall` wherever the part has room. The floor of that rule is for a pocket squeezed between two features; it is not a target. The project's `DESIGN_RULES.md` holds its numbers. There is no pass value under the target: every pocket under it is a row. FAIL under the floor, GROW where nothing is in the way, BLOCKED by a named neighbour. A 2.5 wall with free space all round it bulged when the insert went in (PETG, 0.6 nozzle). **Fix a thin wall in this order:**
  1. Where the outline of the part is free on that side, make the whole wall or shoulder wider.
  2. Move the pocket together with its screw.
  3. A local boss only where the outline cannot move.
  4. Blocked on every side: report the row with what stops it. The owner decides, nobody else.

  Do not start at the boss: a boss on a wall that could simply be wider is the wrong fix. `wall('<part>')` in `insert_pockets.py` is a quick look by hand, against solid bodies and mesh refs at three depths. It sees bodies, not paths: where a part slides in or sweeps past, prove the free space with a sweep before growing into it. After the fix slice the plate, because added material must follow the print orientation. A tighter hole pushes harder on thin walls.
- **A missing relief blocks the export, like a thin wall.** `relief('<part>', dry=True)` lists every pocket that opens straight onto its face and the relief size that fits; run it next to `wall()` and count those rows. A check that only reports (`audit()`'s `no_relief`) gets skipped: a part with 12 pockets and no relief was printed and did not seat on its neighbour. After cutting reliefs run `wall()` again: `relief()` deepens the lead-in by the relief depth, and where a pocket from the opposite face stands close the wall between the two lead-ins shrinks; there cut the relief alone.
- **PLA hides a loose pocket.** PLA prints holes small, so a pocket that is fine in a PLA test can be loose in a CF filament. Test the pocket in the filament the real part uses.
- **Test coupon first.** Before changing every pocket in a project, print a small block with 4 to 7 pockets of different sizes and the hole size engraved by each (about 10 g, 25 minutes). The right one lets a cold insert drop only the pilot band's depth, then needs heat; after install, try to pull the insert out by hand with a screw in it.
- **Install** with a stop: a screw and a flat washer on the insert, so it ends flush. To rescue a loose insert, use 2-part epoxy with the same stop and a greased screw, not superglue: it is brittle and wicks into the thread.
- **Changing pockets that already exist** (`convert`): add a sleeve (outer Ø = old pocket, inner Ø = new hole) from the lead-in floor to the pocket floor and join it at the end of the timeline, one part at a time. Do not edit old features. Afterwards check every pocket: the new diameter's length, the lead-in's length, and that nothing solid is left on the axis (a short core leaves a thin plug). On a long hole with inserts at both ends, treat each end as its own pocket.

## Parts that mate

- Derive a pocket's depth from the thickness of the part that sits in it; never type the number twice. A pocket a few tenths too shallow leaves that part standing proud.
- Two parts that lie on each other take their outline from one function, so a change to one moves both.
- An insert longer than the material it sits in pokes through the other face. Check insert length against floor thickness, and thicken the floor (and what sits on it) if needed.
- **Choose each screw length, then check both ends.** Take a length that is sold (for M3: 6, 8, 10, 12, 14, 16, 20, 25 mm), then check that the tip ends inside the insert or nut and short of the pocket floor, and that the head sits 0.5–2 mm below the surface. If no stocked length fits, deepen the counterbore or fill under the head, rather than leaving the head proud or the tip on the floor. Count the thread engaged: a screw that grips only 2–3 mm of a 4 mm insert pulls out under load.
- **Every screw must be reachable.** A screw goes in along its axis and the hex key follows it: nothing printed may sit in that straight path, not even a thin ledge over the edge of a head seat. Run `tools/fusion/screw_access.py` `access(doc)` after every change near screws; each hit names the part and the distance from the head. A hit by a part mounted later is fine only when the assembly order says so; name it to the user.
- Swapping a fastener for a shorter or longer one moves everything stacked on it by the difference: what sits on it rises or drops, and what sticks out changes length. Work it out and tell the user.

## Cable tie slots

A tie goes in straight. On an assembled arm no tie at all went into tunnels that turn inside: two mouths on one face joined under it (U), or a corner at an edge (L). Neither thin nor thick ties took the corner, with or without support in it.

- One passage from face to face with no corner: through a wall or a lug, or at 45° through an edge. 3 × 5 mm takes ties up to 3.6 wide; keep 2.5 of plastic over it.
- The tie needs room in line with both mouths **on the assembled machine**: 10 mm or more. The `ties` gate pushes a straight tie-sized box through the model both ways (`gate.py check --gate ties`, skill `gate`). Where a board closes the way, the tie goes in before the board; say so.
- A tunnel nobody can see into must be free of support: look at the slice. Bambu supported a flat 5 mm ceiling with bridges allowed to 6; the 3 mm side as the ceiling, or 1 mm × 45° ceiling corners, prints free.

## Shafts, clamps and adjusters

- **A small shaft or stem under torque or bending snaps along a layer line if it was printed standing up.** Strong filaments do not save it: the layer bond is the weak plane. Lay it flat so the layers run along it, or carry the load on a metal pin or a bought shaft.
- **A friction clamp held by one screw on its own rotation axis works loose.** Every turn of the shaft works on that screw. Use at least two screws off the axis, or lock the angle with shape (flats, a key, teeth), not friction alone.
- **An adjuster without a stop gives no feedback.** If the user cannot tell when it is tight enough, it ends up too loose or broken. Give it a scale, a hard stop at the target, or a measured tightening torque.
- **Printed tools need real sections.** Thin tangs on a printed key or fork break on the first firm turn. Use a hex or flats of at least a few millimetres, or a bought hex key.
- **Check a spring's stroke, not only its force.** Small disc springs give high force over only a tenth of a millimetre or so, less than the tolerance of a printed stack, so they cannot set a preload there. Compare the stroke with the tolerance it has to take up.

## Fine relief on the first layer

Thin raised lines printed face down peel off the bed one by one: there is nothing between them. Join them into a net: union the relief with a copy of itself turned about the centre, so the lines cross. On a pattern with 4-fold symmetry turn by 45°; 90° lands the copy on itself.

## Test, then commit

1. Print in cheap material first (PLA, about 10 % infill), for fit only.
2. Measure: seats, insert pockets, gaps between parts fixed in two places, warp on large plates.
3. Write the results in `DESIGN_RULES.md` tagged **[M]**. Nothing is [M] until a real print says so.
4. If a fit is uncertain, print a small coupon with three clearance steps, marked 1, 2, 3, before the whole part.
5. Correct in the slicer, or on the cheapest part, then print the final material. Materials shrink differently, so a PLA sliding fit can bind in a filled nylon.

## Warping

Large parts in nylon blends lift at the corners while the brim stays down. A wider brim does nothing, because shrink in the layers above does the pulling. Cut the part fan to 0–10 %, use fewer walls and lower infill where strength allows, round sharp corners on the bed outline, and cool the bed slowly (`bambu3mf.slow_cooldown`). Dry the filament.

## Visible PLA parts

Layers that take very different times show as bands on PLA walls (see "Even layer times on PLA" in the bambu-project skill). For parts where looks matter, avoid an internal floor or shelf part-way up a visible wall: start floors on the bed, or accept a band at that height and say so.

## A flawed print

Propose one of two classes, and let the user decide:

- **Critical:** the model changes and the part is reprinted before assembly.
- **Tolerable:** patch it by hand now, and put the model fix in for the next reprint.

Record both "now" and "next print" for each flaw, so the model fix is not forgotten. Never reprint a tolerable part unasked.

## Report what was actually checked

A result counts only if it comes from the current model. After any change, earlier checks prove nothing until they are run again. Report each check as passed, failed, or **not verified**, and never fold "not verified" into "passed".

A question to the owner about a part or a place on it always comes with a picture of that place (`tools/fusion/show_part.py`, see the `fusion-modeling` skill): names and coordinates alone cannot be answered in a project of hundreds of parts.

## Check before calling a part done

- [ ] The heat-set gate passes on the part (the `gate` skill)
- [ ] One flat bed face, and orientation noted
- [ ] Every hole and pocket clear after the last join
- [ ] `screw_access.py` finds no printed part in any screw's path (or each hit is a later-mounted part, named)
- [ ] Shafts and stems lie along their layers; clamps on a rotating axis have more than one screw or a shape lock
- [ ] `thin` ends `TOTAL 0` and `wall_thickness.py` shows no neck
- [ ] `insert_pockets.wall()` on every part with insert pockets: no FAIL or GROW row left (a wall under the target only where a named neighbour stops it and the owner waived that row)
- [ ] Mating parts checked against each other, stationary ones too, through the full travel of anything that moves
- [ ] Close-up screenshots looked at
- [ ] Every asymmetry and every "had to" change named to the user
