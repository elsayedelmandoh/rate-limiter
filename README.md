# Rate Limiter

**LeetCode Project:** [Rate Limiter](https://leetcode.com/project/?detail=rate-limiter)

**Difficulty:** Easy · **Time limit:** 45 min · **Topics:** API Design, Backend, Concurrency, Infrastructure, System Design

## Contents

- [Overview](#overview)
- [What the page asks for](#what-the-page-asks-for)
- [What the problem tests](#what-the-problem-tests)
- [Edge cases the page calls out](#edge-cases-the-page-calls-out)
- [Plan](#plan)
- [Setup](#setup)
- [Contributing](#contributing)
- [Author](#author)

## Overview

The project page's background section, word for word:

> Build an in-memory rate limiter for an LLM API gateway where multiple clients share API resources. The limiter must prevent a single client from consuming excessive capacity while safely handling concurrent requests and shared state.

## What the page asks for

The task section, word for word:

> Implement a rate limiter with two configurable strategies: Sliding Window and Token Bucket. The limiter should maintain independent state for each client and resource, correctly determine whether each request should be accepted, and return the remaining capacity and estimated recovery time. The implementation must also maintain accurate statistics and remain correct under concurrent access.

Read as separate requirements, each one still in the page's own words:

| # | Requirement | Page wording |
| --- | --- | --- |
| 1 | Two configurable strategies, Sliding Window and Token Bucket | "two configurable strategies: Sliding Window and Token Bucket" |
| 2 | Independent state per client and per resource | "maintain independent state for each client and resource" |
| 3 | A decision on every request: accepted or not | "correctly determine whether each request should be accepted" |
| 4 | Return remaining capacity and estimated recovery time | "return the remaining capacity and estimated recovery time" |
| 5 | Accurate statistics | "maintain accurate statistics" |
| 6 | Correct under concurrent access | "remain correct under concurrent access" |

Nothing else is specified on the page. The method names, signatures and the exact shape of the returned decision come from the starter interface in the LeetCode editor, not from the description.

## What the problem tests

The page's own list:

- Implementing Sliding Window and Token Bucket rate-limiting algorithms
- Handling time-based expiration and continuous token refills
- Managing shared state and thread safety in a concurrent environment
- Applying basic locking and synchronization mechanisms
- Maintaining isolated state across clients and resources
- Handling edge cases such as rejected requests, exhausted capacity, and partial recovery
- Translating detailed algorithmic requirements into a reliable engineering implementation

## Edge cases the page calls out

The page names these explicitly, in the tests list:

- **Rejected requests** — a request over the limit is refused, and the refusal itself is correct behaviour, not an error.
- **Exhausted capacity** — a key with nothing left must report that state rather than accepting or crashing.
- **Partial recovery** — capacity that has only partly come back. A sliding window frees a slot when the oldest request ages out; a token bucket refills continuously, so "partly recovered" has to be representable.

Also implied by the requirements, though not listed as edge cases: a client that has never been seen before (fresh state), and two resources under the same client that must not share a budget.

## Plan

A way to approach it, in order. This part is a plan, not page requirements.

1. **Pick the interface first.** One entry point per request: client, resource, and how much capacity it asks for. It returns accepted/refused, remaining capacity, and the estimated recovery time. Get this stable before writing either algorithm, so both strategies are interchangeable behind it.
2. **Sliding Window.** Keep a timestamp log per key. On each request drop entries older than the window, then accept if the count plus the cost fits under the limit. Remaining capacity is the limit minus what is in the window. Recovery time is how long until enough of the oldest entries expire.
3. **Token Bucket.** Keep a token count and the last refill time per key. Refill on read: tokens grow with elapsed time up to the capacity. Accept if enough tokens exist for the cost. Recovery time is how long until the bucket holds enough tokens again.
4. **Separate the two strategies cleanly.** Same interface, different internal state. Strategy chosen by config, not by branching inside the request path.
5. **Inject the clock.** Pass time in (or a clock object) instead of reading the system clock inside the algorithm, so tests advance time instantly instead of sleeping.
6. **Locking.** One lock per key, or a lock around the state map plus per-key state, so concurrent requests for the same client and resource serialise but different keys do not block each other. Do the whole read-modify-write inside the lock, including the statistics update, so the numbers stay consistent with the decisions.
7. **Statistics.** Counters for accepted and refused requests, kept per client and per resource. Update them in the same critical section as the decision.
8. **Test it under threads.** Hammer one key from many threads and assert the accepted count never exceeds the limit. Then hammer many keys and assert one client's traffic never moves another client's numbers.
9. **Test time.** Fill a bucket, advance the clock past the refill interval, and check both the new decision and the reported recovery time.

## Setup

This repo starts as the brief plus a place for the solution. The starting files and the exact interface live in the LeetCode editor behind **Practice** on the project page, in whichever language you select there. Once a solution is in place, put the run and test commands in this section.

## Contributing

Solo practice repo. If that changes, open an issue before a pull request.

## Author

**Elsayed Elmandoh** — AI engineer, finishing an MSc in AI and Data Science at Queen's University.

- Portfolio: [elsayedelmandoh.github.io](https://elsayedelmandoh.github.io/)
- GitHub: [@elsayedelmandoh](https://github.com/elsayedelmandoh)
