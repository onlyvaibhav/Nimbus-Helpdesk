# Decisions

Phase 1 uses a cosine distance cutoff of `0.6`, the value already provided in `.env.example`. With the local Chroma default embedding, the closest distances for Q01 to Q11 were 0.226, 0.536, 0.340, 0.322, 0.256, 0.526, 0.784, 0.734, 0.840, 0.729, and 0.710. Q01, Q03, Q04, and Q05 retrieve the expected policy files below the cutoff. Q09 (cricket) and Q10 (pets) return no chunks. The cutoff keeps the required policy answers while rejecting these out-of-scope questions.
