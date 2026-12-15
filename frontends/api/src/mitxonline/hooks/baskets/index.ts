import { basketQueries } from "./queries"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { basketsApi } from "../../clients"
import type {
  AddDiscountResponse,
  BasketWithProduct,
  CheckoutPayload,
} from "@mitodl/mitxonline-api-axios/v0"
import type { MutationHookOptions } from "../../../mutations/mutationMeta"

/**
 * Hook to add a product to the user's basket.
 * Creates or updates the basket, adding the specified product. The response is
 * the basket, so it replaces the current basket's data: a cart opened next
 * shows it without waiting for a refetch.
 */
const useAddToBasket = ({ meta }: MutationHookOptions = {}) => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (productId: number): Promise<BasketWithProduct> => {
      const response = await basketsApi.basketsCreateFromProductCreate({
        product_id: productId,
      })
      return response.data
    },
    onSuccess: (basket) => {
      queryClient.setQueryData(basketQueries.current().queryKey, basket)
    },
    meta,
  })
}

/**
 * Hook to clear the user's basket.
 */
const useClearBasket = ({ meta }: MutationHookOptions = {}) => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (): Promise<void> => {
      await basketsApi.basketsClearDestroy()
    },
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: basketQueries.current().queryKey,
      })
    },
    meta,
  })
}

/**
 * Hook to apply a discount code to the user's basket. The response is the
 * basket as priced after the code, so it replaces the current basket's data.
 */
const useAddDiscount = ({ meta }: MutationHookOptions = {}) => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (discountCode: string): Promise<AddDiscountResponse> => {
      const response = await basketsApi.basketsAddDiscountCreate({
        discount_code: discountCode,
      })
      return response.data
    },
    onSuccess: (data) => {
      queryClient.setQueryData(basketQueries.current().queryKey, data)
    },
    meta,
  })
}

/**
 * Hook to check out the user's basket. Each call creates a pending order (and
 * for Stripe, a payment session), so call it only when the learner asks to pay.
 */
const useCheckout = ({ meta }: MutationHookOptions = {}) =>
  useMutation({
    mutationFn: async (): Promise<CheckoutPayload> => {
      const response = await basketsApi.basketsCheckoutCreate()
      return response.data
    },
    meta,
  })

export {
  basketQueries,
  useAddDiscount,
  useAddToBasket,
  useCheckout,
  useClearBasket,
}
