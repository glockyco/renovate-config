## MODIFIED Requirements

### Requirement: Consumers own project policy

The shared preset MUST NOT define project-specific managers, toolchain updaters, compatibility groups, labels, version restrictions, or security handling. The `routine` label of the routine update policy is the only label the preset defines. Consumer package rules MUST retain precedence over shared group assignments.

#### Scenario: A consumer defines a dedicated group

- **WHEN** a local package rule assigns matching dependencies a group name
- **THEN** those dependencies use the local group rather than the shared routine or upstream group
- **AND** dependencies outside that local match keep their otherwise applicable policy

#### Scenario: A consumer reserves toolchain updates

- **WHEN** a consumer disables a manager or dependency because a dedicated updater owns it
- **THEN** the shared preset does not add a competing updater rule

### Requirement: Routine updates merge themselves

The shared preset MUST set a three-day `minimumReleaseAge` for ordinary updates. Minor, patch, digest, pin, pin digest and lock file maintenance updates are routine. The preset MUST automerge routine updates and label their pull requests `routine`. Major updates MUST NOT automerge or carry the label. A consumer package rule that sets `automerge` to false MUST take precedence and MUST leave the label in place.

#### Scenario: A patch update passes its checks

- **WHEN** a patch release is three days old and the pull request's required checks pass
- **THEN** the update merges without a person

#### Scenario: A digest update is proposed

- **WHEN** Renovate proposes a new digest for a pinned GitHub Action
- **THEN** the pull request carries the `routine` label and merges once its checks pass

#### Scenario: A major update is proposed

- **WHEN** Renovate proposes a major update
- **THEN** it waits for review without the `routine` label

#### Scenario: A repository keeps updates review-only

- **WHEN** a consumer rule sets `automerge` to false for routine updates
- **THEN** those updates wait for review and keep the `routine` label
