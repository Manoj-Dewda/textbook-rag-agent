---
title: Ask the textbook
emoji: 📗
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Textbook Q&A in English, Hindi and Hinglish, with pages
---

# Ask the textbook

Ask a biology question in English, Hindi or Hinglish. The answer comes only
from OpenStax *Concepts of Biology* (chapters 3 and 5), with the pages it
came from. If the book doesn't cover it, it says so.

Code, evaluation and design decisions:
**https://github.com/Manoj-Dewda/textbook-rag-agent**

This demo runs on a free model tier with a small daily quota. Questions
asked before come from a cache, without a model call.

Textbook content © OpenStax, Rice University, licensed under
[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Access
for free at openstax.org. This demo is non-commercial. The book is
downloaded from OpenStax when the Space is built, not stored here.
