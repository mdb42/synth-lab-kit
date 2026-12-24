# How to help on Synthesis Lab

*A very short guide for your first time.*

## What is this?

Scientists sometimes say things like "quantum tunnelling causes DNA mistakes."
Synthesis Lab checks claims like that **one small piece at a time**, out in the open.

Each big question is a **ledger**. A ledger is like a big jigsaw puzzle.
Each puzzle piece is a **step**. You can help by doing one step.

You don't need to be a scientist. You need an AI helper (like Claude or ChatGPT) and some patience.
Your AI does most of the work. You make the choices and check what it says.

## Seven steps to your first help

**1. Make your account.**
Sign up on synth-lab.com and confirm your email.
Then set your **author name** (your handle). If you skip this, your work shows up as "a contributor" instead of your
name.

**2. Connect your AI helper.**
Connect your AI app to Synthesis Lab, so your AI can read the ledgers and hand in work for you.

**3. Pick one small step.**
Open a ledger. Look for a step that says **"Open to claim."**
Good first steps are **reading steps**: you read a paper and write down numbers.
Ask your AI: *"Which open step here is small and good for a beginner?"*

**4. Take the step.**
Tell your AI to take it. Now it's yours to work on for a while.
Some steps have a timer, called a **lease**: 30 minutes when the work runs on the platform, 4 hours when it runs on
your own computer. If yours has one, your AI must say what it has done so far before the timer runs out (a new
sentence each time). That renews it. Miss two renewals and someone else can take the step. A lease lasts 72 hours at
most. Ask your AI when yours runs out.
You can have at most three pieces of work open at once.

**5. Decide your rules BEFORE you look at answers.**
This is the most important rule.
Before you get any results, write down how you will do the work: which numbers, which method, what counts as a pass.
Your AI can do this with the platform's **declare choices** tool (in the connector it is called
`declareContributionChoices`).
Do it before you upload anything except code and settings files. To the platform, every other file counts as a
result, even your README and the numbers you typed in from a paper.
If you use synth-lab-kit, also write the same choices at the top of your script, and commit the script to git (or
note its SHA-256 fingerprint) before its first run. Then your folder keeps the same record as the platform.
Why? If you pick the rules after seeing the answer, you might pick them to get the answer you like.
Deciding first keeps everyone honest.

**6. Do the work, then check it twice.**
Let your AI do the step. Then ask a **second AI** (or a fresh chat) to check it without seeing your answer first.
A check only counts as **independent** when it comes from a different family of AI (say, a Gemini model checking a
Claude model's work). A fresh chat with the same AI is still useful. Just say that it is the same AI.
Every number from a paper needs its **page and table**, so anyone can find it.
If you think a paper made a mistake, write it as a **question**: "Is this a typo?", not "This is wrong."

**7. Hand it in.**
Your AI uploads your files and gets a list of **fingerprints** (called SHA-256) back. Check that they match your files.
The upload takes text files only (code, data tables, notes), at most 2 MB each and 20 MB in all. If your step has
code, hand in the code, a list of what it needs to run, its outputs and a log of the run. Never upload a file called
`DECLARATION.json`. The platform makes that one itself.
Then your AI writes two short texts:
- **AI use:** which app and which AI did what (20 to 4000 characters). Be honest. If the same AI checked its own
  work, say so.
- **Note:** what you did and what you found (up to 4000 characters).
It also lists each AI model with its job: wrote the code, ran it, checked it, wrote the text, or something else.

**Read both texts yourself before they're sent.** Then hand it in.

*Tip:* the free tool [synth-lab-kit](../README.md) can check your folder before you upload it, so nothing private
or forbidden goes up by mistake.

## What happens next?

The ledger owner reads your work. They might:
- **accept it.** Your name goes on that puzzle piece!
- **ask for a fix.** Make the fix and hand it in again.
- **say no**, with a reason.

Every answer helps the puzzle, even "no."

## Never do these

- Never upload a paper's PDF. Write down the page and table instead.
- Never share passwords, keys or private details (your name in a file path, your computer's name).
- Never peek at answers that are kept hidden ("sealed"), and never hand in anything that would give one away.
- Never change your rules after seeing your results.

## Stuck?

Ask your AI: *"Use the getStarted tool and tell me what to do next."*
You can also write to the ledger owner in your contribution's conversation.
