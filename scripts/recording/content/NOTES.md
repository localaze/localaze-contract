# Coffee shop app: how these fixtures were made

These are real responses from the Localaze backend, run locally on 2026-12-08 and built from the working tree at commit `28dff0a`. Each body is saved byte-for-byte as returned, with no pretty-printing.

## Environment

**`staging`.** Every new project gets two environments, `staging` and `production`. `staging` is the root: it promotes to production and has `"production": false`. Writing a value without `environmentId` puts it in the root, so all content and all three releases are in `staging`. The integration key is pinned to `staging`, so every read body says `"environment":"staging"`.

## Releases and bumps

| Version | Change | Bump (release / `read/version`) |
|---|---|---|
| 1.0.0 | 6 keys added | `null`. This is the first release, though the preview before it said `MINOR` and projected 1.0.0 |
| 1.0.1 | `checkout.cta` reworded in en/de/es | `PATCH` |
| 2.0.0 | `order.ready` gains `{$counter :number}` in en/de/es | `MAJOR` |

What the platform said about each release (`detail` in the classification files):

- 1.0.1, `checkout.cta`, PATCH: `Wording changed. The signature is the same, so call sites are safe.`
- 2.0.0, `order.ready`, MAJOR: `Signature changed: (drink:STRING, name:STRING) became (counter:NUMBER, drink:STRING, name:STRING). Generated code will not compile.`

## Files

- `<V>/manifest.json`: `GET /api/v1/read/manifest?version=<V>`. `strict` was left at its default, `true`.
- `<V>/translations-<lang>.json`: `GET /api/v1/read/translations/<lang>?format=resolved&version=<V>`
- `<V>/version.json`: `GET /api/v1/read/version`, fetched right after release `<V>` was cut, while `<V>` was live. `2.0.0/version.json` is also the "after the final release" capture the brief calls `version-2.0.0.json`. Following the requested layout, no separate top-level copy was kept.
- `classification-1.0.1.json` / `classification-2.0.0.json`: `GET /api/v1/environments/{env}/releases/1/compare/2` and `.../2/compare/3`, called with the release numbers, not semver. This endpoint returns the `ReleaseDiff`: the bump, `projectedSemver` (the target version) and, per changed key, the status, severity, `detail` and per-language `source` (new) and `target` (old) text. It was fetched after each cut, so `currentLive` equals the new version. The previews taken before each cut (`next-version`, `release-diff`) have the same bump and detail, with `currentLive` set to the previous version. They are not kept here.
- `headers.txt`: every response header block seen on the read endpoints, with a summary at the top.

## Call sequence

Base URL is `http://localhost:18999`. Platform calls were sent with `X-User-Id: demo-owner` (dev identity), read calls with `X-Localaze-Key`.

```
POST /api/v1/workspaces                               {"name":"Coffee shop","slug":"coffee-shop"}
     → 403 "Only a platform administrator can do this." The API was restarted with PLATFORM_ADMINS=demo-owner, then the call was repeated → 201
POST /api/v1/workspaces/{ws}/projects                 {"name":"Coffee shop app","slug":"coffee-shop-app","defaultSourceLanguage":"en"}
POST /api/v1/projects/{p}/languages                   {"languageTag":"de"}
POST /api/v1/projects/{p}/languages                   {"languageTag":"es"}
GET  /api/v1/projects/{p}/environments                → staging (root), production
POST /api/v1/projects/{p}/keys                        {"name":"home.greeting"}   ×6: promo.banner, menu.title, cart.items, checkout.cta, order.ready
# for each key × en, de, es:
PUT  /api/v1/keys/{k}/values/{lang}                   {"content":"<MF2>"}        → status DRAFT
POST /api/v1/keys/{k}/values/{lang}/confirm                                      → status APPROVED
     (cart.items/es confirm → 400 "Cannot confirm: es needs a 'many' form and it is missing". Fixed below.)
PUT  /api/v1/keys/{cart.items}/values/es              (with a many variant)  + confirm → APPROVED
GET  /api/v1/environments/{staging}/next-version      → projected 1.0.0, MINOR (6 × "Added. Nothing calls it yet, so nothing can break.")
GET  /api/v1/environments/{staging}/release-diff
POST /api/v1/environments/{staging}/releases          (no body) → 1.0.0, bump null
POST /api/v1/projects/{p}/integrations                {"name":"Coffee shop demo app","environmentId":"{staging}"} → key lz_dU6yyWNE…
GET  /api/v1/read/version                             → 1.0.0/version.json
PUT+confirm checkout.cta en/de/es                     "Order for pickup" / "Zur Abholung bestellen" / "Pedir para recoger"
GET  next-version, release-diff                       → projected 1.0.1, PATCH
POST /api/v1/environments/{staging}/releases          → 1.0.1, PATCH
GET  /api/v1/environments/{staging}/releases/1/compare/2   → classification-1.0.1.json
GET  /api/v1/read/version                             → 1.0.1/version.json
PUT+confirm order.ready en/de/es                      (with {$counter :number})
GET  next-version, release-diff                       → projected 2.0.0, MAJOR
POST /api/v1/environments/{staging}/releases          → 2.0.0, MAJOR
GET  /api/v1/environments/{staging}/releases/2/compare/3   → classification-2.0.0.json
GET  /api/v1/read/version                             → 2.0.0/version.json
GET  /api/v1/read/manifest?version=V                  ┐
GET  /api/v1/read/translations/{en,de,es}?format=resolved&version=V ┘  for V = 1.0.0, 1.0.1, 2.0.0
GET  /api/v1/read/translations/en?format=resolved     (live, for headers only; body not kept here)
GET  /api/v1/read/manifest?version=2.0.0  + If-None-Match: "manifest-2.0.0-38413df3a18cee1b" → 304
```

## Messages as stored (MF2)

| Key | en | de | es |
|---|---|---|---|
| home.greeting | `Good morning, {$name}` | `Guten Morgen, {$name}` | `Buenos días, {$name}` |
| promo.banner | `Free pastry with any latte` | `Gratis Gebäck zu jedem Latte` | `Un pastelito gratis con cualquier latte` |
| menu.title | `Today's menu` | `Tageskarte` | `Menú del día` |
| checkout.cta 1.0.0 | `Buy now` | `Jetzt kaufen` | `Comprar ahora` |
| checkout.cta 1.0.1+ | `Order for pickup` | `Zur Abholung bestellen` | `Pedir para recoger` |
| order.ready ≤1.0.1 | `{$name}, your {$drink} is ready` | `{$name}, dein {$drink} ist fertig` | `{$name}, tu {$drink} está listo` |
| order.ready 2.0.0 | `{$name}, your {$drink} is ready at counter {$counter :number}` | `{$name}, dein {$drink} ist an Theke {$counter :number} fertig` | `{$name}, tu {$drink} está listo en el mostrador {$counter :number}` |

cart.items:
```
en: .input {$count :number}\n.match $count\none {{{$count} drink in your bag}}\n* {{{$count} drinks in your bag}}
de: .input {$count :number}\n.match $count\none {{{$count} Getränk in deiner Tasche}}\n* {{{$count} Getränke in deiner Tasche}}
es: .input {$count :number}\n.match $count\none {{{$count} bebida en tu bolsa}}\nmany {{{$count} de bebidas en tu bolsa}}\n* {{{$count} bebidas en tu bolsa}}
```

## Things that may surprise you

1. **Creating a workspace needs a platform administrator.** With dev identity, the `X-User-Id` user must be listed in `PLATFORM_ADMINS`. That user then became workspace OWNER and project ADMIN, and could confirm its own translations because no second reviewer is required.
2. **Spanish plurals need a `many` variant.** CLDR's `es` has `one`, `many` (1,000,000 and other large round numbers, as in "1 000 000 de bebidas") and `other`. The platform refuses to confirm an `es` plural without `many`, even when `*` is present. The fix was the `many` line above.
3. **The manifest's `variantKeys` for cart.items is `["one","*"]`, the source language's variants only.** The `es` resolved translation still carries `one`, `many` and `*`. `pluralRules` in the manifest lists only the non-`other` categories: en/de `{"one":"(i == 1 && v == 0)"}`, es `{"many":"…","one":"n == 1"}`.
4. **The first release has `bump: null`.** The pre-cut preview said MINOR and projected 1.0.0, but the cut release and `read/version` both report `null` for 1.0.0.
5. **Parameter order differs.** The manifest and resolved `params` list parameters in order of first appearance (`name, drink, counter`). The classification text sorts them alphabetically (`(counter:NUMBER, drink:STRING, name:STRING)`).
6. **Parameter types.** `{$name}` and `{$drink}` with no annotation are typed `STRING`. `{$counter :number}` and `{$count :number}` are `NUMBER`. Resolved parts look like `{"var":"counter","type":"NUMBER"}` and `{"text":"…"}`.
7. **The 1.0.0 and 1.0.1 manifests are identical apart from `version`.** They have the same `contentHash` (`798140c4f2c134ca`), because a wording change does not change the shape. Their ETags differ only in the semver prefix.
8. **A live body and a pinned body differ only in `"pinned":false`.** That was checked on `translations/en`. Pinned and live responses also get different edge-cache headers (see `headers.txt`). `/read/version` has no ETag.
9. **`available` in `read/version` lists the newest version first:** `["2.0.0","1.0.1","1.0.0"]`.

## How it was run (nothing in the repository was changed)

- The `target/` jar in the repository was older than the source (1 Dec), so the backend was copied without `target/` into the scratchpad (`../../build/localaze`) and built there with JDK 21: `mvn -DskipTests -Djacoco.skip=true package`.
- It ran with `SPRING_PROFILES_ACTIVE=local DB_PORT=5499 RATE_LIMIT_ENABLED=false PUBLIC_BASE_URL=http://localhost:18999 SERVER_PORT=18999 MANAGEMENT_PORT=19099 TRASH_PURGE_ENABLED=false PLATFORM_ADMINS=demo-owner`. Port 18080 was not used because the user's own `localaze-api-1` container holds it.
- The database was a throwaway `postgres:17-alpine` named `lz-gif-db` on 127.0.0.1:5499, migrated by Flyway on startup.
- Afterwards the API process was stopped and `docker stop lz-gif-db` was run; the container was started with `--rm`, so it is gone. The integration key above only ever existed in that throwaway database.
