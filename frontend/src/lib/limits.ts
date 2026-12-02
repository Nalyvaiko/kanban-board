/**
 * Maximum text lengths the API accepts (backend `models.py`, documented as
 * `maxLength` in openapi.yaml). Set on inputs as `maxLength` so the browser
 * stops typing at the limit instead of the API rejecting the save.
 */
export const LIMITS = {
  name: 100,
  title: 200,
  description: 20_000,
  comment: 10_000,
} as const;
