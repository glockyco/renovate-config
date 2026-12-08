## MODIFIED Requirements

### Requirement: Routine updates merge themselves

The shared preset MUST set a three-day `minimumReleaseAge` for ordinary updates. Minor, patch, digest, pin digest and lock file maintenance updates are routine, and so is a pin that keeps the major version of the current value. The preset MUST automerge routine updates and label their pull requests `routine`. Major updates and pins to a new major MUST NOT automerge or carry the label. A consumer package rule that sets `automerge` to false MUST take precedence and MUST leave the label in place.

#### Scenario: A patch update passes its checks

- **WHEN** a patch release is three days old and the pull request's required checks pass
- **THEN** the update merges without a person

#### Scenario: A digest update is proposed

- **WHEN** Renovate proposes a new digest for a pinned GitHub Action
- **THEN** the pull request carries the `routine` label and merges once its checks pass

#### Scenario: A major update is proposed

- **WHEN** Renovate proposes a major update
- **THEN** it waits for review without the `routine` label

#### Scenario: A pin stays within the current major

- **WHEN** Renovate pins `^4.11.1` to `4.14.0`
- **THEN** the pull request carries the `routine` label and merges once its checks pass

#### Scenario: A pin reaches a new major

- **WHEN** Renovate pins the bare NuGet minimum `10.0.14` to `[11.0.0]`
- **THEN** it waits for review without the `routine` label

#### Scenario: A repository keeps updates review-only

- **WHEN** a consumer rule sets `automerge` to false for routine updates
- **THEN** those updates wait for review and keep the `routine` label
