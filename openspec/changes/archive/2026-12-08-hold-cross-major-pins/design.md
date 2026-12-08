# Design

## Decisions

Detect a cross-major pin with `matchJsonata`, comparing the first number of the current value with the pinned major. Renovate computes a pin's `newVersion` and `newMajor` from the highest release that the current value allows, and the update carries no other record of the current major. A current value without a number, such as `*`, is not routine.

Split the routine rule instead of adding a later rule that turns automerge off, because Renovate merges labels across rules and a later rule cannot remove `routine`.
