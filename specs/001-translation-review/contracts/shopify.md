# Contract: Shopify Admin GraphQL Operations

Version `2027-01` (release candidate), held in one constant. Endpoint and authentication in
research.md, R2. Every operation below is listed with its reference page; field names are taken
from those pages. Source enum literals come from `STORE_SOURCE_VALUES` (research.md, R1).

| Operation | Purpose | Used by | Reference |
|-----------|---------|---------|-----------|
| `POST /admin/oauth/access_token` | Client credentials grant | all store commands | [grant](https://shopify.dev/docs/apps/build/authentication-authorization/client-credentials-grant) |
| `translatableResources(resourceType: PRODUCT)` | Read every product's title, description, digests, and `it`/`nl` translations with `source` and `outdated` | `serve` | [query](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/translatableResources) |
| `translatableResource(resourceId:)` | Re-read one product before a decision or undo, and after loading it | `serve`, `sample load`, `verify-store` | [query](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/translatableResource) |
| `translationsRegister` | Approve, edit, undo; load sample translations | `serve --write`, `sample load`, `verify-store` | [mutation](https://shopify.dev/docs/api/admin-graphql/2027-01/mutations/translationsRegister) |
| `translationsRemove` | Reject, undo of an approve or edit that created a translation | `serve --write` | [mutation](https://shopify.dev/docs/api/admin-graphql/2027-01/mutations/translationsRemove) |
| `shopLocales` | Check the main language is English and `it` and `nl` are enabled | `serve`, `sample load`, `verify-store` | [query](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/shopLocales) |
| `products` | Read each product's `onlineStoreUrl`, null when it is not published. Observed on a development store behind its password page: null for published products too. Then `onlineStorePreviewUrl` is used if `status` is `ACTIVE` and `publishedAt` is in the past. The address in another language adds the language code to the path ([languages](https://help.shopify.com/en/manual/markets/languages/manage-languages)) | `serve` | [Product](https://shopify.dev/docs/api/admin-graphql/2027-01/objects/Product) |
| `shopLocales { published }` | Leave out links in a language that customers cannot see, and missing texts in a language that is not enabled | `serve` | [query](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/shopLocales) |
| `products(query: "tag:\"translation-review-demo\"")` | Find demo products (exact tag re-checked) | `sample load`, `sample reset` | [query](https://shopify.dev/docs/api/admin-graphql/2027-01/queries/products) |
| `productCreate`, `productUpdate`, `productDelete` | Create, update, delete demo products | `sample load`, `sample reset`, `verify-store` | [create](https://shopify.dev/docs/api/admin-graphql/2027-01/mutations/productCreate) · [update](https://shopify.dev/docs/api/admin-graphql/latest/mutations/productUpdate) · [delete](https://shopify.dev/docs/api/admin-graphql/latest/mutations/productDelete) |
| `__type(name: "TranslationSource")` | Read the source enum values | `verify-store` | [introspection](https://shopify.dev/docs/api/admin-graphql) |
| `scope` in the access token response | Check granted scopes (FR-035) | all store commands | [client credentials grant](https://shopify.dev/docs/apps/build/authentication-authorization/access-tokens/client-credentials-grant) |

## Client behaviour

- Pages of 50 via `first`/`after` until `pageInfo.hasNextPage` is false.
- `THROTTLED`: wait as `throttleStatus` requires (at least 1 s), retry queries up to 5 times.
- Mutations are never retried automatically, and are refused unless the client was made for writing.
- `SHOPIFY_STORE` must be a `myshopify.com` address, since the client secret is sent to it.
- Any top-level `errors`, non-200 status or non-empty `userErrors` raises `StoreError` carrying
  the operation name and the code, field and message; the decision's `STARTED` entry gets a
  `FAILED` outcome.
- Tokens, secrets and request headers are never put in `StoreError` or any log (FR-034,
  research.md, R13).
- Demo products are created with `status: DRAFT`.
- Source values in requests and recorded responses are the literals `AUTO_TRANSLATED`, `MANUAL`,
  `UNKNOWN`.

## Test doubles

Tests replace the HTTP transport with recorded JSON responses shaped like the reference pages; no
test reaches the network.
