# Preview a pasted article

A user who pastes Japanese article text gets a list of the team it names, with items, abilities and spreads. It is read from the text alone, before any AI call and without a key.

## Sub-features

- `paste-open` switches the input from URL to text.
- `paste-empty` warns when the text names no team.
- `paste-team` lists six Pokémon and the game.

## How to get to it (user POV)

- On Analysis Home, choose `Article Text` under `Input method` and paste into `Article text`.

## Driving it with verify.py

Run `verify.py drive pasted-text --run <ID>`. It does this:

- **No team.** Choose `Article Text`, enter `今日はいい天気です。` and leave the box. A warning says no Pokémon names were found, and there is no preview list.
- **Team.** Replace the text with the article from `tests/fixtures/sites/yakkun_champions_mc_empoleon.html`. The heading reads `Team preview: 6 found · Pokémon Champions`, and the first row is Empoleon, Chople Berry, Competitive, `32/0/0/19/0/15`. `Analyze` stays disabled, because there is no key.
- **Proof.** `02-team.png` shows the six rows. `transcript.txt` holds their text.

## Gotchas

- The preview appears when the box loses focus, not while typing.
- Seen 16 December 2026: in the Dark theme the text in this box is near-white on white, so the pasted text cannot be read. The value is still there (see the ARIA snapshot).
- Streamlit icon names such as `warning` or `info` can show as words next to messages. Match the message, not the whole line.
