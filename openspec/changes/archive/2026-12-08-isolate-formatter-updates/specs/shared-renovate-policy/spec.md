## ADDED Requirements

### Requirement: Shared policy isolates formatter updates

The shared preset MUST pin Prettier and its plugins, Biome, dprint, CSharpier, Ruff, Black and isort, and MUST group their updates as `formatters` after the routine group rule. Formatter updates MUST remain routine. Consumer groups MUST take precedence.

#### Scenario: A formatter release is available

- **WHEN** a formatter has a minor or patch update
- **THEN** it is proposed in the `formatters` pull request with the `routine` label rather than in `non-major dependencies`

#### Scenario: Lock file maintenance runs

- **WHEN** lock file maintenance refreshes a consumer's lock files after its formatters are pinned
- **THEN** the formatters keep their pinned versions

#### Scenario: A consumer groups a formatter itself

- **WHEN** a consumer's later package rule assigns a formatter its own group
- **THEN** that group replaces `formatters`
