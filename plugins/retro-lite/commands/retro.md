---
description: Look back over this conversation, find what went wrong, and pick short rules for the rest of the session
allowed-tools: AskUserQuestion
disable-model-invocation: true
---

Review the conversation you are in now, then offer short rules that would prevent the same problems for the rest of it.

Use only what is already in this conversation. Don't open, search or change any file, don't run anything, and don't look for other conversations. The only tool to use is AskUserQuestion, in step 3.

## 1. Find what went wrong

Go through the conversation from the start and note each time one of these happened:

- **You were corrected:** the user said something was wrong, repeated an instruction, or asked for work to be undone.
- **You were stopped:** the user interrupted you or declined an action.
- **An action failed:** an error came back from a tool, such as a script that crashed, a program that isn't installed, a path that doesn't exist, or an edit that didn't match the file.
- **You repeated yourself:** you tried the same failing approach more than once, or redid work.

Count only what you can point to in the conversation. Don't count text that merely quotes or discusses an error. If the start of the conversation is only available to you as a summary, say that earlier problems may be missing.

## 2. Write the retro

Keep it short:

- One line: how many corrections, stops and failed actions you found. If a number is an estimate, say "about".
- A table of the problems, most costly first: what happened, how many times, and one specific example in at most 12 words.

If nothing went wrong, say so in one line and stop.

## 3. Offer rules

Draft up to four rules. Each must come from a problem in the table that happened at least twice, or that the user corrected even once. Each is one sentence of at most 25 words that says what to do, and is specific to this work. Skip anything the user has already told you to do as a standing instruction, unless you broke it; then restate it more precisely.

If no problem qualifies, say there is nothing worth a rule and stop.

Ask one AskUserQuestion question: "Which rules should I follow for the rest of this session?" Set `multiSelect` to true, with one option per rule. Label: two to five words naming the habit. Description: the exact rule, then the problem it prevents. If there is only one rule, offer it along with a second option, "None".

Then:

- Follow the ticked rules from now until this conversation ends.
- List them once as plain text, so the user can copy them if they want to keep them. Don't save them anywhere.
- If none are ticked, say nothing changed.

If you can't ask questions, list the rules as suggestions and don't adopt any.
