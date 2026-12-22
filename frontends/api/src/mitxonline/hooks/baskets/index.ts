import { useMutation } from "@tanstack/react-query"
import { basketsApi } from "../../clients"
import type { BasketWithProduct } from "@mitodl/mitxonline-api-axios/v0"
import type { MutationHookOptions } from "../../../mutations/mutationMeta"

/**
 * Hook to add a product to the user's basket.
 * Creates or updates the basket, adding the specified product.
 */
const useAddToBasket = ({ meta }: MutationHookOptions = {}) => {
  return useMutation({
    mutationFn: async (productId: number): Promise<BasketWithProduct> => {
      const response = await basketsApi.basketsCreateFromProductCreate({
        product_id: productId,
      })
      return response.data
    },
    meta,
  })
}

/**
 * Hook to clear the user's basket.
 */
const useClearBasket = ({ meta }: MutationHookOptions = {}) => {
  return useMutation({
    mutationFn: async (): Promise<void> => {
      await basketsApi.basketsClearDestroy()
    },
    meta,
  })
}

export { useAddToBasket, useClearBasket }
