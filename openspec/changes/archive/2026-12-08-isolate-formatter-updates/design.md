# Design

## Decisions

Match formatters by package name: Prettier and its plugins, Biome, dprint, CSharpier, Ruff, Black and isort. These are the tools whose new release rewrites existing files. Linters stay in the routine group, because a new lint finding names the file that needs work instead of reformatting the repository.

Pin the formatters rather than only grouping them. A group cannot stop lock file maintenance from resolving a newer release inside the declared range, and that is how prettier-plugin-svelte 4.2 reached ardenfall-compendium. After the pin, only the `formatters` pull request moves them.

## Risks

A formatter outside the list still joins the routine group. Consumers can add a local rule, and the list can grow when another formatter appears in the fleet.
