import type { UserPricingProduct } from "@mitodl/mitxonline-api-axios/v0"
import { discountKind, formatPrice } from "@/common/mitxonline"
import type { AppliedSavings } from "./enrollTypes"

const toNumericPrice = (value: unknown): number | null => {
  if (typeof value === "number" && Number.isFinite(value)) return value
  if (typeof value === "string") {
    const parsed = Number.parseFloat(value)
    if (Number.isFinite(parsed)) return parsed
  }
  return null
}

/**
 * The rows a quote subtracts into, or null when it takes nothing off. Shared by
 * the course and program price hooks: the quote answers the same question for
 * either product, and the wording that differs between them belongs to the
 * views, not here.
 */
export const toAppliedSavings = (
  quote: UserPricingProduct | undefined,
): AppliedSavings | null => {
  const discount = quote?.discount
  const amountOff = discount ? toNumericPrice(discount.amount_off) : null
  // A discount worth nothing cannot reach us — the backend keeps a candidate
  // only while it beats the running price — so this guard is defensive.
  if (!quote || !discount || amountOff === null || amountOff <= 0) return null
  return {
    fullPrice: formatPrice(quote.price),
    amountOff: formatPrice(amountOff),
    todaysPrice: formatPrice(quote.user_price),
    sourceTitle: discount.source?.title ?? null,
    kind: discountKind(discount),
  }
}

/**
 * The savings a program page shows. A credit is earned by buying one of the
 * program's own courses and is worded throughout as an upgrade to the full
 * program, which a page presenting that program as a single course cannot say.
 * Every other discount, financial aid above all, applies just as much there as
 * on the program page, and shows.
 */
export const programAppliedSavings = (
  breakdown: AppliedSavings | null,
  displayAsCourse?: boolean,
): AppliedSavings | null =>
  displayAsCourse && breakdown?.kind === "credit" ? null : breakdown

export { toNumericPrice }
