# From a search referral to a lesson idea

Give your MCP client this request after connecting your channel:

> Use the YouTube Studio MCP to help choose my next algorithm lesson. Confirm which channel is connected. Read last calendar month’s YouTube Search terms and my top five videos by watch time. Check whether I already cover the strongest learner question. Use at most one page of public search and one page of top-level comments on a relevant video. Give me two possible angles, one recommendation, links to the evidence and one thing I can test before scripting.

If you are using a public API key alone, try this version:

> Start with my channel handle and my recent uploads. Find one plausible follow-up to an existing algorithm lesson. Show which public video or viewer question prompted it and what you would still need my private Analytics to check.

## An illustrative brief

Imagine a sorting channel with a general quicksort lesson. Suppose its connected search-term report includes “quicksort duplicate values,” and a sampled comment asks why values equal to the pivot need sorting again. These are fictional inputs for this walkthrough. No channel statistics or actual viewer comments appear here.

The referral gives us a phrase a viewer used to reach this imagined channel. The comment adds a particular confusion that could fit inside “duplicate values.” A live report would cite the dated search-term row and link the sampled comment or video. We still do not know how many people across YouTube type the phrase.

| Candidate | What the viewer can do afterward | Why choose it |
| --- | --- | --- |
| Three-way quicksort on repeated values | Mark the part of an array that can skip recursion | Addresses the question about values equal to the pivot directly |
| Compare two partition implementations | Trace how each implementation places values equal to its pivot | Fits a viewer who already understands recursion and wants to read code |

**Editorial choice.** Start with the first angle. Put `[4, 2, 4, 1, 4]` on screen with pivot `4`. A three-way partition can leave `[2, 1 | 4, 4, 4]`. Ask which values still need sorting. The three fours are in their final block. The two smaller values still need work. Then show how the recursive calls skip the middle block. [Sedgewick and Wayne’s three-way quicksort implementation](https://algs4.cs.princeton.edu/23quicksort/Quick3way.java.html)

**Working title.** “Quicksort With Duplicates: Which Values Can You Skip?”

**Thumbnail.** Show the five values after partitioning. Bracket the middle block of fours and place a question mark over the two smaller values.

**Description opening.** “Trace three-way quicksort on five values, three of them equal to the pivot. Then follow the two recursive calls to see which values still need sorting.”

**Optional tags.** `three-way quicksort`, `3-way quicksort`, `quick sort`. These are editorial variants. YouTube gives tags a limited role and specifically mentions common misspellings as a useful case. [YouTube’s tag guidance](https://support.google.com/youtube/answer/146402)

**Before scripting.** Show that partitioned array to one learner and ask which block to sort next and why. If they choose the fours, the lesson has a concrete misconception to address. If they pick the smaller block but cannot explain the boundary, spend the example on how the boundaries move.
