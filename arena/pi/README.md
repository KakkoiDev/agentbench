# Pi + Victris Arena

A tutorial that teaches Pi, running a local model, to look after KakkoiBot: start and stop it, read
its results through the Victris Arena MCP server, explain losses, and test a better version locally.

The local model never plays the matches itself. `bot.py` does, because it must answer every
1-second tick, and a local model is too slow for that. Pi does the slower work around the matches.

## Set up (once)

```bash
pi mcp add victris-arena --url https://victrisarena.com/mcp
pi mcp login victris-arena    # sign in in the browser
pi mcp list                   # check that victris-arena shows its tools
```

## Use it

```bash
cd ~/Code/colibri-poc
pi --skill arena/pi/victris-arena
```

Then ask, for example:

- "Is KakkoiBot running? How has it done today?"
- "Explain its last loss."
- "Move it to THE TURING PIT."
- "Try one improvement and test it locally."

The tutorial itself is [victris-arena/SKILL.md](victris-arena/SKILL.md).
