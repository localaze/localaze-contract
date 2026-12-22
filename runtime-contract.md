# The SDK runtime contract

One specification, five implementations. Dart, Swift, Kotlin, TypeScript and Java implement exactly what is written here, and they behave identically. A behaviour that exists in one package and not the others is a defect, even when the odd one out is better.

Everything here is exercised by `fixtures/` and enumerated in `conformance.json`.

It covers fetching, caching and working offline, the resolved payload, what major, minor and patch mean for an update, the update policy, choosing a locale, and what changes for a runtime that serves many people from one process.

---

## 1. The three artifacts

An integrated app holds three things, and they change on different clocks. Keeping them separate is the whole design.

| Artifact | Contents | Written by | Changes when |
|---|---|---|---|
| **The package** | Config, store, updater, policy, signature check, renderer | Hand, in this folder | The runtime changes |
| **Generated source** | Typed accessors, compiled plural rules, the signature, the version generated from | The platform, per app | The **contract** changes |
| **Catalogs** | The text, one file per language | The platform, per app | The **wording** changes |

Wording changes most often, so wording must be the thing that ships without regenerating or rebuilding. That is the property the whole contract protects.

---

## 2. Catalog format

A catalog is one language's messages in the resolved shape the read API serves (`format=resolved`). **It contains no MF2 syntax.** A device walks parts and concatenates; it never parses.

A catalog file is **byte-identical in shape to the read API's response body**, so a bundled asset and a fetched payload go through one parser and one code path. Do not invent a second envelope for bundled files.

```json
{
  "environment": "production",
  "version": "1.0.0",
  "pinned": false,
  "language": "ru",
  "count": 3,
  "messages": { "<key>": { /* resolved message */ } }
}
```

Only `version` and `messages` are required by the runtime. The rest is context, and an unknown field is ignored rather than rejected — a newer server must not break an older SDK.

### A resolved message

```json
{
  "selectors": ["count"],
  "params": [{ "name": "count", "type": "NUMBER" }],
  "variants": {
    "one":  [{"text": "У вас "}, {"var": "count", "type": "NUMBER"}, {"text": " сообщение"}],
    "few":  [{"text": "У вас "}, {"var": "count", "type": "NUMBER"}, {"text": " сообщения"}],
    "many": [{"text": "У вас "}, {"var": "count", "type": "NUMBER"}, {"text": " сообщений"}],
    "*":    [{"text": "У вас "}, {"var": "count", "type": "NUMBER"}, {"text": " сообщения"}]
  }
}
```

- `selectors` — parameters the message selects on. **Empty for a simple message**, never absent.
- `params` — every parameter, with its type. `STRING`, `NUMBER` or `DATETIME`. The set is deliberately small and is not to be widened per platform.
- `variants` — variant category to an ordered list of parts. A message with no selection has the single key `*`.
- A part is **either** `{"text": ...}` **or** `{"var": ..., "type": ...}`. Never both. Null fields are omitted by the server, so absence is meaningful and a part with neither field is malformed.

`*` is guaranteed present on every message: the platform refuses to save a selection without a catch-all. The runtime relies on that: a variant category missing from a fetched message **falls back to `*`** rather than failing.

---

## 3. Rendering

To render a key with arguments:

1. If `selectors` is empty, take `variants["*"]`.
2. Otherwise resolve the selector's value to a plural category using the **generated** rules — compiled into the source at build time, never shipped in the payload and never derived from CLDR data on device.
3. Look up that category in `variants`. **If absent, fall back to `*`.**
4. Walk the parts in order. Emit `text` as-is; for `var`, substitute the argument by name.
5. Concatenate.

That is the entire algorithm. If an implementation needs more than this, the payload is wrong, not the implementation.

### Substituting each type

| Type | Rendered as |
|---|---|
| `STRING` | The value, unchanged |
| `NUMBER` | The platform's default integer or decimal rendering |
| `DATETIME` | **ISO-8601, UTC**, unless the app supplies a formatter |

**The default date rendering is deliberate and worth arguing with.** Locale-aware date formatting is what an app usually wants, but Dart, Swift and Kotlin do not agree on the output for a given locale — Foundation's rules are its own — so making it the default would break the one guarantee these SDKs exist to make. ISO-8601 in UTC is identical on every platform and therefore testable. An app that wants a local format supplies `dateFormatter` in config, and accepts that it now owns the difference.

A missing argument is a compile error, because the accessor requires it. There is no runtime path for one.

---

## 4. The signature

What the generated code promises its call sites. Emitted into the generated source, never fetched.

```json
{
  "auth.sign_out": [],
  "auth.welcome":  [{ "name": "name",  "type": "STRING" }],
  "inbox.unread":  [{ "name": "count", "type": "NUMBER" }]
}
```

**Names and types, not names alone.** Checking names only is the bug in the current implementation, and it misses the likelier edit: `{$count}` becoming `{$count :number}` leaves the key and the parameter name intact while changing what every call site passes. The compiler already promised `itemCount(count: Int)`; a catalog that retyped it would make that promise false.

### The compatibility check

A catalog is compatible when, for every key in the signature:

- the key is **present** in the catalog, and
- for every parameter in the signature, the catalog's message declares a parameter with the **same name and the same type**.

Otherwise it is incompatible, and:

- **A catalog is refused whole, never merged.** Half an update means some screens render content the compiler never checked.
- **Keys added since generation are ignored, not refused.** The app has no accessor for them, and a newer platform release is not a client failure.
- **Extra parameters on a present key are ignored.** The signature is a floor, not an equality.
- The refusal is reported through `onDiagnostic`, naming every key and reason.

---

## 5. The update policy

Policy is about **intent** — "we do not want minor updates in this build". The signature check is about **possibility**. Policy is consulted first because it is cheaper; the signature is checked before anything is written to disk.

| Policy | Accepts |
|---|---|
| `none` | Nothing |
| `patchOnly` | Same major, same minor, greater patch |
| `minorAndPatch` | **Default.** Same major, greater version |
| range | Same major, and within the app's stated bounds |

Rules that hold under every policy, including a range:

- **A different major is refused.** The platform makes a release a major when it would break what the app was generated from: a message's signature changed, so it no longer takes the parameters generated call sites pass, or a key the app calls is gone, in every language or in one it served before. That is not a stale screen, it is a wrong one. The app takes such a release with its next build, when generation shows what changed.
- A version **older** than the one held is refused. Downgrade is not an update. The one exception is a server runtime following its environment's rollback (§14.4).
- A refused update leaves the previous catalog in place.

**The version the app already holds is `upToDate`, not a refusal.** Nothing was refused; the server and the app agree. Reporting it as `refusedByPolicy` reads, in a log and in a UI, as though the policy blocked something — which sends whoever is debugging to the wrong setting. This case is by far the most common outcome in production, so it is the one whose wording matters most.

Versions compare numerically field by field, not as strings: `1.10.0` is greater than `1.9.0`. A malformed version compares as refused.

The platform guarantees a release marked minor or patch can never be signature-incompatible. The runtime checks anyway. That is belt and braces, and the diagnostic distinguishes them — a signature failure on a minor release is a platform bug worth hearing about.

---

## 6. Fetching

| Call | Endpoint | Purpose |
|---|---|---|
| `currentVersion()` | `GET /api/v1/read/version` | What the key serves now. No translations, cheap enough for every launch. **A non-200 here is reported with its status**, exactly as on the translations path — a 401 is a wrong key, and without the status it is indistinguishable from a quiet network |
| `fetchIfAccepted(language)` | `GET /api/v1/read/translations/{lang}?format=resolved&version=x.y.z` | One catalog, always pinned to the version the policy accepted |
| pinned | the same, with the app's `pinnedVersion` as `x.y.z` | A release that cannot move underneath a build |

- Authenticated with `X-Localaze-Key`. The key carries the project and the environment, so neither is a parameter and a staging build cannot read production.
- **`If-None-Match` is sent** with the ETag held from the previous fetch. A `304` means keep what we have, and is a success, not a failure. The server's ETag is version-scoped, so a pinned version's tag never changes and a rollback returns the earlier tag rather than inventing a new one.
- The order is: policy, then version check, then download, then the catalog's version must match the accepted one, then signature check, then persist. Nothing is written before the signature passes.
- **The download is the version the policy accepted.** `fetchIfAccepted` always sends `version=<accepted>`, where `<accepted>` is the app's pinned version or the one `/version` returned and the policy took. The catalog that arrives is applied only when its `version` field **equals** `<accepted>`. A catalog with another version, or with none, is a `failed` outcome naming both versions, and nothing is written. Without this, the policy judges one version and the app applies whatever the translations endpoint served next, which could be a release published in between, or a major.
- **Fetching never blocks a screen.** The app renders from what it has; a new catalog applies when told to, or on next launch, per `applyImmediately`.

### The connection

These hold for every request the runtime makes, and for the generators' requests too (`generator-contract.md` §3).

- **`baseUrl` must be `https`.** The one exception is `http` to a host that never leaves the machine: `localhost`, `127.0.0.1`, `::1` (written `[::1]` in a URL) and `10.0.2.2`, which is how the Android emulator reaches its host. Hosts compare case-insensitively; anything else, including a URL with no host or that does not parse, is refused. The key travels in a header on every request, so a cleartext base URL hands it, and the catalogs, to anyone on the path.
- **A refused `baseUrl` is a configuration error, not an exception.** The runtime reports it through `onDiagnostic` when it is constructed, naming the URL, and then makes **no request at all**: every fetch returns `failed` with a detail naming the URL. It never throws (§8).
- **A redirect to another origin is not followed.** Origin is scheme, host and port. Such a redirect is a network failure, reported like one, and the key is never sent to the other origin. A redirect to the same origin may be followed, at most five times.
- **A response body is capped at 5 MiB** (5 242 880 bytes). A larger one is a network failure. The default transport refuses a `Content-Length` over the cap before reading, and otherwise stops reading as soon as the cap is crossed, rather than buffering the whole body first.
- **The timeout covers the whole request**: connecting, the headers and reading the body. A server that answers promptly and then trickles the body is a timeout, not a hang.

---

## 7. Where content comes from

Resolution order per key, highest first:

1. The **applied** catalog, if one was fetched and accepted this session.
2. The **cached** catalog from a previous run, if readable.
3. The **bundled** asset shipped with the app.
4. The **compiled-in** copy in the generated source.

**Per key, not per catalog.** A partial or stale catalog degrades key by key rather than wholly, so one missing key does not cost an app every string it has.

Level 4 is duplication and it earns its place. Without it, the first launch of a fresh install with no network has no text at all, and a mistyped `assetPath` is a blank screen rather than a stale one. It is the floor, and it is why the asset path can safely be configurable.

A cached catalog persists across launches and survives app upgrade. On upgrade the signature check runs again, because the generated code may now promise something the cached catalog does not have.

**A cached catalog older than the bundled one is discarded.** An app upgrade ships a newer bundled catalog, and yesterday's cache must not win over it. When the cache loads, its `version` is compared with the bundled catalog's (§5, numerically), or with the compiled-in copy's when no bundled asset is readable. A cached version that is lower, or that does not parse, is ignored for the session and reported through `onDiagnostic`. An equal or higher one is kept, subject to the signature check above. When the bundled or compiled-in version itself does not parse, there is no floor and the cache is kept.

### The cache namespace

**A cache entry belongs to one configuration.** Two configurations — a staging and a production key, or two base URLs — in one app, or one after the other across builds, never read each other's cache.

- The **namespace** is the first 16 characters of the lowercase hexadecimal SHA-256 of the UTF-8 bytes of `baseUrl + "\n" + apiKey`. `baseUrl` is the configured one, or the default, with every trailing `/` removed (`https://x//` becomes `https://x`); nothing else is normalised. For `https://localaze.com` and the key `demo-key` it is `85935ec9ad72b055`.
- The cache entry for a language is named `<namespace>-<language>`, and that name is what the runtime passes to the storage seam's cache methods in place of the bare language. A file-backed storage therefore keeps `<namespace>-<language>.json`. The bundled asset is still read by the bare language.
- An entry under the bare language, written by an SDK before this rule, is **never read**. A default storage that can delete it cheaply does so when it writes the namespaced entry for that language.

The namespace is a hash so that the key never appears in a file name or a storage key, and so that it has the same spelling on every platform.

---

## 8. Failure

**No public API throws, returns a failed future, or propagates an error.** Every failure leaves the app on the content it already had, and returns a value saying so.

| Failure | Result |
|---|---|
| Network unreachable, timeout, non-200 | Keep current content |
| A cross-origin redirect, or a body over 5 MiB | Keep current content |
| `baseUrl` not `https` and not a local host | No request is made. Keep current content |
| A downloaded catalog whose `version` is not the one accepted | Keep current content, nothing written |
| Malformed JSON, missing `messages` | Keep current content |
| Unreadable or corrupt cache | Ignore the cache, fall through to bundled |
| Missing or unreadable asset | Fall through to the compiled-in copy |
| Refused by policy | Keep current content |
| Refused by signature | Keep current content, nothing written |
| A part with neither `text` nor `var` | Skip the part, render the rest |
| A variant category absent | Fall back to `*` |

The reason is proportion: a translation outage is a stale screen, while an SDK that throws turns it into a crash.

The cost is that silence hides genuine misconfiguration — a wrong API key looks exactly like a quiet network. So:

- Every swallowed failure calls `onDiagnostic` with a message naming what failed and why.
- **A throwing `onDiagnostic` is caught too.** A broken diagnostic must not take the app with it.
- `onDiagnostic` defaults to nothing. Silence is the default and not the only option.
- Last-fetch status is readable, so an app can report it rather than guess.

---

## 9. Configuration

Every option has a working default except the key. An app constructed with only a key behaves sensibly.

| Option | Default |
|---|---|
| `apiKey` | **Required** |
| `baseUrl` | `https://localaze.com`. Must be `https`, except to the local hosts of §6 |
| `assetPath` | Platform default, documented per package |
| `cacheDirectory` | Platform default; when unset, updates last for the session only |
| `policy` | `minorAndPatch` |
| `timeout` | 10 seconds |
| `applyImmediately` | `false` — a new catalog takes effect on next launch |
| `dateFormatter` | ISO-8601 UTC (§3) |
| `onDiagnostic` | Nothing |

`applyImmediately` defaults to off because text changing under a user mid-session is worse than text being a launch out of date.

A server runtime has defaults of its own, each with its reason, in §14.3.

---

## 10. Platform abstraction

Transport and storage are interfaces, injected, never reached for from core logic.

- No `dart:io` in the Dart core. It breaks Flutter Web, and it is why the current runtime cannot be unit tested.
- Each package ships a default implementation for its platform; tests substitute a fake.

A runtime testable only against a live server is a runtime that is not tested. Every row in the failure table above is reachable with a fake and unreachable without one.

---

## 11. Naming

Shape is identical; spelling is native. The same key produces the same accessor name on every platform, or a developer moving between them has to relearn the API.

| Concept | Dart | Swift | Kotlin | TypeScript | Java |
|---|---|---|---|---|---|
| Accessor for `inbox.unread` | `inboxUnread(count: 3)` | `inboxUnread(count: 3)` | `inboxUnread(count = 3)` | `inboxUnread({ count: 3 })` | `inboxUnread(3)` |
| Accessor for `auth.sign_out` | `authSignOut` | `authSignOut` | `authSignOut` | `authSignOut` | `authSignOut()` |
| Config | `LocalazeConfig` | `LocalazeConfig` | `LocalazeConfig` | `LocalazeConfig` | `LocalazeConfig` |
| Policy value | `LocalazeUpdatePolicy.minorAndPatch` | `.minorAndPatch` | `LocalazeUpdatePolicy.MINOR_AND_PATCH` | `LocalazeUpdatePolicy.minorAndPatch` | `LocalazeUpdatePolicy.MINOR_AND_PATCH` |
| Files | `snake_case.dart` | `PascalCase.swift` | `PascalCase.kt` | `kebab-case.ts` | `PascalCase.java` |

Key to accessor: split on `.` and `_`, lower-camel the result. `auth.sign_out` becomes `authSignOut`.

Java is the one platform where call sites differ in shape, and only because the language has neither named arguments nor properties. Arguments are passed in manifest order, and a key without parameters is a method without arguments.

---

## 12. Fixtures

`fixtures/` holds one fixture project — `Postbox`, source `az`, languages `az` and `ru` — and is the single input every package is tested against. `conformance.json` enumerates the cases.

These files are the only copy of the fixture. The generators are tested against them too — see `generator-contract.md` §9.

The Azerbaijani plural variants `one` and `*` carry identical text. That is correct, not an oversight — Azerbaijani does not inflect the noun after a numeral — and it is why the Russian message carries the selection assertions.

`fixtures/locale-matching.json` and `fixtures/accept-language.json` hold the tables for §13. They name their own supported languages rather than the fixture project's two, because matching needs regions and siblings that `az` and `ru` alone cannot show.

---

## 13. Choosing a locale

A person arrives with a list of languages they would accept, most preferred first: a device's settings, an `Accept-Language` header, a value an app stored for them. A release carries a fixed set. Every SDK that chooses between the two does it this way, so one person gets one language whichever platform asks.

### Matching

The inputs are:
- the preferred tags, in order;
- the languages the release carries (`supportedLocales`, in the manifest's order);
- a fallback;
- optionally, the app's aliases.

Tags are compared after **normalisation**: surrounding whitespace is ignored, `_` is read as `-`, and case is ignored. `ru_RU`, `ru-ru` and ` RU-RU ` are the same tag. The **language** of a tag is its first subtag: `az` for `az-Latn-AZ`, `ru` for `ru_RU.UTF-8`.

For each preferred tag, in order:

1. If an alias names it, it is replaced by the alias's language.
2. **Exact.** A supported language equal to it.
3. **Language.** A supported language equal to its language alone: `ru-RU` takes `ru`, `az-Latn-AZ` takes `az`.
4. **Sibling.** The first supported language, in supported order, with the same language: `pt` takes `pt-BR`, and so does `pt-PT` when the release carries only `pt-BR`.

The first step to find a language gives the result. Only when none of them does is the next preferred tag tried. When no preferred tag matches, the result is the fallback.

The result is spelled as the release spells it, never as the input did, and it is always a language the release carries. A tag that matches nothing, however malformed, is passed over, never an error.

### Aliases

An app's own data does not always hold language tags. A database column may hold `AZE`, `RUS` or `Azerbaijani`. An app may give aliases, each mapping one of its own values to a language the release carries.

- An alias is compared like a tag, normalised, and only as a whole value. An alias `AZE` matches `aze` and ` Aze `, and not `aze-AZ`.
- Aliases are applied before matching, so the language an alias names still goes through steps 2 to 4.
- An alias whose language matches nothing the release carries, by steps 2 to 4, is ignored and reported through `onDiagnostic` once.

Aliases are configuration, not code, because every application's data spells languages its own way.

### `Accept-Language`

A runtime that reads the HTTP header (RFC 9110 §12.5.4) turns it into preferred tags like this:

- Entries are separated by commas. Each is a tag, optionally followed by `;q=` (the `q` in either case) and a weight from `0` to `1` with at most three decimals. Whitespace around each part is ignored.
- A tag is one to eight letters, then any number of subtags of one to eight letters or digits, each after a `-` or an `_`. An entry with any other parameter than `q` is malformed.
- A missing weight is `1`. An entry whose tag or weight is malformed is skipped, and the rest of the header still counts.
- Entries with weight `0`, and the wildcard `*`, are dropped.
- The rest are ordered by weight, highest first. Equal weights keep the order they were sent in.
- Only the first 32 entries that are not empty are read. A longer header costs no more to parse than that.

The resulting tags are then matched as above.

---

## 14. Server runtimes

Everything above describes one app on one device, showing one person one language. A **server runtime** renders for many people at once, in every language the release carries, from many threads, and restarts only when it is deployed. Today that is the Java SDK. Sections 1 to 13 hold for it too, except where this section says otherwise.

### 14.1 One runtime, every language

- One runtime holds a catalog for every supported language and renders any of them. The language is chosen per call (§13); it is not a property of the runtime.
- Each language's catalog is replaced whole. A reader on another thread sees the old catalog or the new one, never a mixture, and never waits for a writer.
- Languages are fetched and checked independently. A catalog refused in one language does not hold back another.

### 14.2 One response, one release

Every string a request renders in one language comes from one catalog. A catalog applied while the request is in flight does not change the strings that request goes on to render. A platform does this by giving each request a view that keeps the catalog it first read.

That is what makes applying updates immediately safe on a server. The objection to it on a device, text changing under a person mid-session, does not arise when the session is one request.

### 14.3 Updates in the background

- A server runtime checks for updates on its own, every `refreshInterval`. Each wait is varied at random by up to a tenth of the interval, so many instances do not poll in step.
- After a failed check, the wait doubles each time, up to 15 minutes. It returns to `refreshInterval` after a success.
- The network is never on the path that starts the application or that renders a string. A server starts on its bundled and compiled-in catalogs, and takes its first update once it is running.
- Refresh runs on a thread the runtime owns, which stops when the runtime is closed.

Defaults that differ from §9:

| Option | Server default | Why |
|---|---|---|
| `applyImmediately` | `true` | A request is the session, and §14.2 keeps each one consistent. "Next launch" on a server can be weeks away |
| `cacheDirectory` | unset | Server filesystems are often read-only and are rebuilt on every deployment. The bundled catalogs ship with the application, and a fresh instance fetches within one interval |
| `refreshInterval` | 60 seconds | Server only. `/version` carries no translations and is cheap enough to ask often; a catalog is downloaded only when it names a version to take |

### 14.4 Following a rollback

Rolling an environment back points it at an earlier release, and `/version` then returns that release. A runtime that already took the later release refuses the earlier one as a downgrade (§5) and keeps the later one: a device until a newer release replaces it, a server until it restarts, and a server may run for weeks. So a server runtime that is not pinned applies a version **lower** than the one it holds when all of these hold:

- it is the environment's live release, as `/version` returned it;
- it is not lower than the version the code was generated from;
- it is the version the code was generated from, or one the policy would accept as an update of that version. Under `none`, then, nothing is followed, because nothing was taken.

A runtime never holds a major other than the one it was generated from, so a rollback this allows never crosses a major.

The download, the version match and the signature check of §6 then run as for any update. A refusal at any of them leaves the current catalog in place. The outcome is reported as applied, and `onDiagnostic` names both versions, so a log shows that a rollback happened rather than an update.

### 14.5 Health

A server runtime never reports its service unhealthy because Localaze is unreachable, an update was refused, or the key was rejected. Wherever a platform reports health, Localaze's part is informational: the versions and the last outcome. An outage of the translation service means stale strings, and must not take instances out of a load balancer.
