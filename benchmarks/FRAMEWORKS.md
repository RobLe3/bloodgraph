# Framework and embedded-source checks

## Next.js file routes, index v24

Run `make test` and `python3 tests/next_routes.py --node "$NODE24"` after preparing the [pinned peers](LOOKUPS.md). The [upstream resolver](https://github.com/colbymchenry/codegraph/blob/84428f98/src/resolution/frameworks/nextjs.ts) distinguishes pages from API handlers. The [navigation pass](https://github.com/colbymchenry/codegraph/blob/84428f98/src/resolution/next-router-synthesizer.ts) connects JSX links to destinations.

A temporary project has a config, a root page, a grouped dynamic product page, a Pages Router index, two App Router HTTP methods and one Pages Router API endpoint. Neither a layout nor a parallel slot is a page. An anchor on the root page points at a concrete product. The key is authored independently. Compare the entire route list, path, start line, outgoing edge type and target name, plus all navigation pairs.

| Engine | Routes and target edges | Navigation pairs |
|---|---:|---:|
| CodeGraph 1.6.7 | 6/6 | 1/1 |
| CodeGraph 84428f98 | 6/6 | 1/1 |
| Bloodgraph v23 | 0/6 | 0/1 |
| Bloodgraph v24 | 6/6 | 1/1 |

Additional Bloodgraph-only checks cover CLI and MCP queries, ambiguous ownership, project boundaries, catch-all segments, group stripping and false links in a string, a nested helper and a same-line neighbor. Removing a destination and editing API exports produced the same stored graph as a rebuild. Removing the config removed its routes. Manifest-only edits changed activation under a connected fresh reader.

The native adapter derives routes in the index transaction. It scopes them to the nearest detected project and never evaluates configs. Only recognized named default declarations and exported HTTP functions are bound. A route points to declaration source, not a fictional URL span. The navigation pass handles literal internal anchor and Link hrefs on supported page functions. It skips competing dynamic destinations. Complex exports, custom link identities, optional catch-all base paths, programmatic navigation, middleware and complete framework parity remain unverified. Route synthesis currently rebuilds on edits in activated workspaces. This is not a speed result.
