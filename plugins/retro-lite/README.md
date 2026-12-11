# Retro Lite

Look back over the conversation you're in, find what went wrong, and pick short rules for the rest of the session.

Long sessions go wrong in the same few ways: a tool that isn't installed gets called again, an instruction gets forgotten, a fix is tried twice. Retro Lite has Claude review the current conversation, list those problems, and suggest up to four one-line rules. You tick the ones you want, and Claude follows them until the session ends.

## Examples

1. **Partway through a long session.** Get a list of what has gone wrong so far, and tick rules for the rest of it:

   ```
   /retro-lite:retro
   ```

2. **After you've corrected Claude a few times.** Run the same command, then ask about a correction that matters to you:

   ```
   Make the second rule stricter: always ask before you delete anything.
   ```

3. **At the end of a session.** Run it once more, then ask for a recap you can copy:

   ```
   Give me the rules I picked as a plain list, with the problem each one prevents.
   ```

## What it reads, writes and sends

- **Instructions only.** Retro Lite contains no code.
- **Reads** only the conversation you run it in. It opens no files and no earlier conversations.
- **Writes** nothing. The rules you tick apply until the session ends. They're shown as text, so you can copy any you want to keep.
- **Sends** nothing anywhere else. The review is part of your Claude conversation, like anything else you ask Claude.

## Limits

- The counts are Claude's own reading of the conversation, so treat them as approximate.
- In a very long session, Claude may have only a summary of the early part, and can miss problems from it.
- It can't tell you what repeats across sessions.

If it says nothing went wrong but you remember a problem, mention the problem and run it again.

Source, issues, and a fuller version that scores sessions over time: https://github.com/hvp004/agent-retro
