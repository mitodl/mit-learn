import { useAddToBasket, useClearBasket } from "api/mitxonline-hooks/baskets"
import type { MutationHookOptions } from "api/mutation-meta"
import type { EnrollmentTarget } from "api/mitxonline-hooks/enrollment"
import type { BasketWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import { useRouter } from "next-nprogress-bar"
import { legacyCartUrl } from "@/common/mitxonline"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import { CART_VIEW } from "@/common/urls"
import { useComplianceGate } from "./useComplianceGate"

/**
 * Replaces the basket's contents with a single product and sends the user to
 * checkout.
 *
 * This is the one path every paid enrollment takes, so the compliance check
 * lives behind it: a new checkout entry point cannot skip it. With the
 * `learn-cart` flag on, the checkout is Learn's `/cart`, which collects and
 * checks the profile itself. With it off, the check is the compliance gate,
 * run here before the product is added. If the user dismisses the gate,
 * nothing is added and no redirect happens — callers see a resolved promise
 * with no navigation, so a cancel never reads as a failure.
 *
 * Given the `target` the product is for, the gate also runs the real export
 * compliance check (`ensureEligibility`), so profile data CyberSource rejects
 * is fixed here rather than discovered at checkout.
 */
const useReplaceBasketItem = (opts: MutationHookOptions = {}) => {
  const addToBasket = useAddToBasket(opts)
  const clearBasket = useClearBasket(opts)
  const { ensureCompliance, ensureEligibility } = useComplianceGate()
  const learnCart = useFeatureFlag(FeatureFlags.LearnCart)
  const router = useRouter()
  const gate = async (target?: EnrollmentTarget) => {
    if (learnCart) return true
    return target ? ensureEligibility(target) : ensureCompliance()
  }

  const redirect = (basket: BasketWithProduct, onRedirect?: () => void) => {
    if (learnCart) {
      onRedirect?.()
      router.push(CART_VIEW)
    } else {
      window.location.assign(legacyCartUrl(basket.id))
    }
  }

  // Returns void, like the `useMutation` mutate it stands in for, so call sites
  // stay fire-and-forget and don't acquire a promise to handle.
  //
  // `onRedirect` runs just before the learner is sent to Learn's cart (not
  // MITx Online's), e.g. to close a dialog: that is a client-side navigation,
  // which leaves open modals open.
  const mutate = (
    productId: number,
    target?: EnrollmentTarget,
    { onRedirect }: { onRedirect?: () => void } = {},
  ) => {
    void gate(target).then((allowed) => {
      if (!allowed) return
      addToBasket.reset()
      clearBasket.mutate(undefined, {
        onSuccess: () =>
          addToBasket.mutate(productId, {
            onSuccess: (basket) => redirect(basket, onRedirect),
          }),
      })
    })
  }

  const mutateAsync = async (productId: number, target?: EnrollmentTarget) => {
    if (!(await gate(target))) return
    addToBasket.reset()
    await clearBasket.mutateAsync()
    const basket = await addToBasket.mutateAsync(productId)
    redirect(basket)
  }

  return {
    mutate,
    mutateAsync,
    isPending: clearBasket.isPending || addToBasket.isPending,
    // The error itself, not a boolean, so call sites can prefer a 400 `detail`.
    // `addToBasket` wins: its 400 carries the product-specific explanation.
    error: addToBasket.error ?? clearBasket.error,
  }
}

export { useReplaceBasketItem }
