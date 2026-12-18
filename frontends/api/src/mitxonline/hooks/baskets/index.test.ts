import { act, renderHook, waitFor } from "@testing-library/react"
import { useQuery } from "@tanstack/react-query"
import { setupReactQueryTest } from "../../../hooks/test-utils"
import { setMockResponse } from "../../../test-utils"
import { factories, urls } from "../../test-utils"
import {
  basketQueries,
  useAddDiscount,
  useAddToBasket,
  useCheckout,
  useClearBasket,
} from "./index"

const renderCurrentBasket = () => {
  const { wrapper } = setupReactQueryTest()
  return renderHook(() => useQuery(basketQueries.current()), { wrapper })
}

describe("basketQueries.current", () => {
  test("is the learner's one basket", async () => {
    const basket = factories.baskets.basket()
    setMockResponse.get(urls.baskets.current(), [basket])

    const { result } = renderCurrentBasket()

    await waitFor(() => expect(result.current.data).toEqual(basket))
  })

  test("is null when the learner has no basket", async () => {
    setMockResponse.get(urls.baskets.current(), [])

    const { result } = renderCurrentBasket()

    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toBeNull()
  })
})

describe("useAddDiscount", () => {
  test("POSTs the code and makes the response the current basket", async () => {
    const response = factories.baskets.addDiscountResponse()
    setMockResponse.get(urls.baskets.current(), [factories.baskets.basket()])
    setMockResponse.post(urls.baskets.addDiscount("SAVE10"), response)
    const { wrapper } = setupReactQueryTest()
    const { result } = renderHook(
      () => ({
        basket: useQuery(basketQueries.current()),
        addDiscount: useAddDiscount(),
      }),
      { wrapper },
    )
    await waitFor(() => expect(result.current.basket.isSuccess).toBe(true))

    act(() => result.current.addDiscount.mutate("SAVE10"))

    await waitFor(() => expect(result.current.basket.data).toEqual(response))
    expect(result.current.addDiscount.data).toEqual(response)
  })
})

describe("useCheckout", () => {
  test("POSTs to checkout and returns the payload", async () => {
    const payload = factories.baskets.checkoutPayload()
    setMockResponse.post(urls.baskets.checkout(), payload)
    const { wrapper } = setupReactQueryTest()

    const { result } = renderHook(() => useCheckout(), { wrapper })
    act(() => result.current.mutate())

    await waitFor(() => expect(result.current.data).toEqual(payload))
  })
})

describe("basket mutations", () => {
  /**
   * Renders the current basket beside a mutation, with an empty basket that
   * the next load replaces with `updated`.
   */
  const renderWithChangingBasket = async <T>(useMutationHook: () => T) => {
    const updated = factories.baskets.basket()
    let baskets: unknown[] = []
    setMockResponse.get(urls.baskets.current(), () => baskets)
    const { wrapper } = setupReactQueryTest()
    const { result } = renderHook(
      () => ({
        basket: useQuery(basketQueries.current()),
        mutation: useMutationHook(),
      }),
      { wrapper },
    )
    await waitFor(() => expect(result.current.basket.isSuccess).toBe(true))
    baskets = [updated]
    return { result, updated }
  }

  test("useAddToBasket makes the response the current basket", async () => {
    const product = factories.baskets.product()
    const added = factories.baskets.basket()
    setMockResponse.post(urls.baskets.createFromProduct(product.id), added)
    const { result } = await renderWithChangingBasket(useAddToBasket)

    act(() => result.current.mutation.mutate(product.id))

    await waitFor(() => expect(result.current.basket.data).toEqual(added))
  })

  test("useClearBasket refetches the current basket", async () => {
    setMockResponse.delete(urls.baskets.clear(), null)
    const { result, updated } = await renderWithChangingBasket(useClearBasket)

    act(() => result.current.mutation.mutate())

    await waitFor(() => expect(result.current.basket.data).toEqual(updated))
  })
})
